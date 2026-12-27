import asyncio
from pathlib import Path
from weakref import WeakSet

from mitmproxy import flow, http, tcp, udp
from mitmproxy.proxy import commands, events, layers
from mitmproxy.proxy.layer import NextLayer

from catchall.rules.matching import Locations


class ConnectionRecord:
    def __init__(self, layer, view, recording=lambda: True):
        self.layer = layer
        self.view = view
        self.recording = recording
        context = layer.context
        self.protocol = "QUIC" if isinstance(layer, layers.ServerQuicLayer) else "TLS"
        flow_class = tcp.TCPFlow if context.client.transport_protocol == "tcp" else udp.UDPFlow
        self.record = flow_class(context.client, context.server)
        self.record.metadata["catchall_bytes"] = 0
        self.record.comment = self.protocol + " · 握手中"
        self.blocked = False
        self.decrypt: bool | None = None
        self.pending = None
        self.view.add([self.record])

    def count(self, size):
        if not self.recording():
            return
        self.record.metadata["catchall_bytes"] += size
        if self.pending is None:
            self.pending = asyncio.get_running_loop().call_later(0.5, self.refresh)

    def refresh(self):
        self.pending = None
        self.view.update([self.record])

    def status(self, mode):
        address, port = self.record.server_conn.address
        host = self.record.client_conn.sni or address
        protocol = "HTTPS" if mode == "透传" and port == 443 else self.protocol
        self.record.comment = f"{protocol} {mode} · {host}"
        self.view.update([self.record])

    def handle_event(self, event):
        client = self.record.client_conn
        if self.blocked:
            if not isinstance(event, events.ConnectionClosed):
                yield commands.CloseConnection(client)
            return
        if isinstance(event, events.DataReceived) and event.connection is client:
            self.count(len(event.data))
        for command in self.layer.handle_event(event):
            if isinstance(command, commands.SendData) and command.connection is client:
                self.count(len(command.data))
            yield command

    def finish(self):
        if self.pending:
            self.pending.cancel()
        error = self.record.client_conn.error or self.record.server_conn.error
        if self.blocked:
            self.refresh()
        elif error:
            self.record.error = flow.Error(error)
            parse_error = self.protocol == "QUIC" and error.startswith("Cannot parse QUIC header:")
            self.status("解析失败" if parse_error else "连接失败")
        else:
            self.refresh()


class ConnectionLog:
    def __init__(self, master):
        self.view = master.view
        self.options = master.options
        self.options.add_option("desk_recording", bool, True, "Record new flows in catchAll")
        self.skipped = WeakSet()
        self.add_flows = self.view.add
        self.view.add = self.record_flows
        intercept = master.addons.get("intercept")
        self.matches_breakpoint = intercept.should_intercept
        intercept.should_intercept = self.should_intercept
        self.handlers = master.addons.get("proxyserver").connections
        directory = Path(self.options.confdir)
        self.ssl = Locations(directory / "ssl-rules.json", ssl=True)
        self.blocks = Locations(directory / "block-list.json")
        self.active = {}

    def recording(self):
        return self.options.desk_recording

    def record_flows(self, records):
        if self.recording():
            self.add_flows(records)
        else:
            self.skipped.update(records)

    def should_intercept(self, record):
        return (self.recording() and record not in self.skipped
                and "desk_block" not in record.metadata and self.matches_breakpoint(record))

    def requestheaders(self, flow):
        request = flow.request
        address = flow.server_conn.address
        rule = self.blocks.blocked(request.pretty_host, address[0] if address else request.host,
                                   request.port, request.scheme, request.path)
        if not rule or flow.response or flow.error:
            return
        flow.metadata["desk_block"] = rule
        flow.comment = "Blocked · " + rule["host"] + rule["path"]
        if self.blocks.config["mode"] == "403":
            flow.response = http.Response.make(403, b"Blocked by catchAll")
        else:
            flow.kill()
        self.view.update([flow])

    def next_layer(self, nextlayer):
        client = nextlayer.context.client
        if isinstance(nextlayer.layer, (layers.TCPLayer, layers.UDPLayer)) and not client.tls:
            nextlayer.layer.flow = None
        if isinstance(nextlayer.layer, (layers.ServerTLSLayer, layers.ServerQuicLayer)) and client.id not in self.active:
            entry = ConnectionRecord(nextlayer.layer, self.view, self.recording)
            self.active[client.id] = entry
            nextlayer.layer = entry

    @property
    def keyword(self):
        active = self.ssl.active
        if not active:
            return ""
        if any(rule["exclude"] or rule["port"] for rule in active):
            return None
        if any(rule["keyword"] == "*" for rule in active):
            return "*"
        if len(active) == 1 and active[0]["match"] == "keyword":
            return active[0]["keyword"]
        return None

    def set_keyword(self, keyword):
        self.set_rules([] if keyword == "" else [{"keyword": keyword, "enabled": True}])

    def set_rules(self, items):
        self.ssl.update({"rules": items, "version": self.ssl.version})
        self.reconnect()

    def connection_policy(self, host, destination):
        decrypt = self.ssl.decrypt(host, *destination)
        # A 403 requires readable HTTP. Opaque connections can only be dropped.
        if decrypt and self.blocks.config["mode"] == "403":
            return decrypt, None
        return decrypt, self.blocks.blocked(host, *destination, "https")

    def reconnect(self):
        for client_id, entry in list(self.active.items()):
            if entry.decrypt is None or entry.blocked:
                continue
            client = entry.record.client_conn
            decrypt, blocked = self.connection_policy(client.sni, entry.record.server_conn.address)
            if entry.decrypt == decrypt and not blocked:
                continue
            handler = self.handlers.get(client_id)
            if handler and client in handler.transports:
                handler.close_connection(client)
                entry.decrypt = None

    def tls_clienthello(self, data):
        decrypt, blocked = self.connection_policy(data.client_hello.sni, data.context.server.address)
        if blocked and (entry := self.active.get(data.context.client.id)):
            entry.blocked = True
            entry.record.metadata["desk_block"] = blocked
            entry.status("Blocked · " + blocked["host"])
            return
        data.ignore_connection = not decrypt
        if entry := self.active.get(data.context.client.id):
            entry.decrypt = decrypt
            if not decrypt and isinstance(entry.layer, layers.ServerQuicLayer):
                client_quic = entry.layer.child_layer
                client_quic.child_layer = NextLayer(data.context, ask_on_start=False)
            entry.status("握手中" if decrypt else "透传")

    def tls_established_client(self, data):
        if entry := self.active.get(data.context.client.id):
            entry.status("已解密")

    def client_disconnected(self, client):
        if entry := self.active.pop(client.id, None):
            entry.finish()
