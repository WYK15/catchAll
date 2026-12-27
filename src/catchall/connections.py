"""TLS/QUIC connection summaries for the keyword-controlled mitmweb instance."""
import asyncio
import json
import re
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path
from weakref import WeakSet

from mitmproxy import contentviews, exceptions, flow, http, io, tcp, udp
from mitmproxy.addons import export
from mitmproxy.contentviews._view_json import JSONContentview
from mitmproxy.proxy import commands, events, layers
from mitmproxy.proxy.layer import NextLayer
from mitmproxy.tools.web import app
from mitmproxy.utils import strutils
from tornado.template import Template
from .locations import Locations


class RequestJSONView(JSONContentview):
    name = "JSON"

    def render_priority(self, data, metadata):
        priority = super().render_priority(data, metadata)
        if priority or not isinstance(metadata.http_message, http.Request):
            return priority
        if not data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"{", b"[")):
            return 0
        try:
            json.loads(data)
        except (ValueError, RecursionError):
            return 0
        return 2


def connection_json(record, data):
    if isinstance(record, http.HTTPFlow):
        data["url"] = record.request.pretty_url
    if "messages_meta" in data and "catchall_bytes" in record.metadata:
        data["messages_meta"]["contentLength"] = record.metadata["catchall_bytes"]
        end = record.client_conn.timestamp_end
        data["messages_meta"]["timestamp_last"] = end
        if end and not data["server_conn"]["timestamp_end"]:
            data["server_conn"]["timestamp_end"] = end
    return data


class DeskIndex(app.IndexHandler):
    def render_string(self, template_name, **kwargs):
        page = super().render_string(template_name, **kwargs)
        style = b"""<style>
        .flow-table { container-type: inline-size }
        .flow-table .col-comment { width: clamp(230px, 24cqw, 360px) }
        .flow-table .col-timestamp { width: 184px }
        .flow-table .col-time { width: 62px }
        @supports (anchor-scope: --path) {
            .flow-table tr:has(.col-icon:is([title=tcp],[title=udp])):has(.col-comment:not(:empty)) {
                position: relative;
                anchor-scope: --path;
                --label: clamp(320px, 26cqw, 360px);
                & .col-path {
                    anchor-name: --path;
                    text-indent: var(--label);
                }
                & .col-comment {
                    position: absolute;
                    position-anchor: --path;
                    left: anchor(left);
                    top: 0;
                    width: min(var(--label), anchor-size(width));
                    height: 100%;
                    line-height: 30px;
                    padding-block: 0;
                    font-weight: 600;
                    box-shadow: inset 3px 0 #269888;
                }
            }
        }
        @container (max-width: 940px) {
            .flow-table .col-timestamp { display: none }
            .flow-table .col-status { width: 56px }
            .flow-table .col-comment { width: 210px }
        }
        @container (max-width: 720px) {
            .flow-table .col-icon, .flow-table .col-time { display: none }
            .flow-table .col-size { width: 58px }
            .flow-table table { min-width: 620px }
        }
        </style>"""
        script = b'<script type="module" src="/ssl-tab.js" data-xsrf="' + self.xsrf_token + b'"></script>'
        return page.replace(b"</head>", style + script + b"</head>")


class TabScript(app.RequestHandler):
    def get(self, filename):
        self.set_header("Content-Type", "text/javascript; charset=utf-8")
        self.write((Path(__file__).parent / "web/static/js" / filename).read_bytes())


class BreakpointConfig(app.RequestHandler):
    def get(self):
        self.set_header("Cache-Control", "no-store")
        self.write(self.master.addons.get("keyworddesk").breakpoints({"action": "get"}))

    def post(self):
        if len(self.request.body) > 48 * 1024:
            self.set_status(413)
            self.write({"error": "提交的配置过长。"})
            return
        payload = self.json
        try:
            if not isinstance(payload, dict):
                raise ValueError("断点规则格式有误。")
            self.write(self.master.addons.get("keyworddesk").breakpoints({
                **payload, "action": "set",
            }))
        except ValueError as error:
            self.set_status(400)
            self.write({"error": str(error)})


class LocationConfig(app.RequestHandler):
    def initialize(self, connections, settings):
        self.connections = connections
        self.locations = settings

    def get(self):
        self.set_header("Cache-Control", "no-store")
        data = dict(self.locations.config, version=self.locations.version)
        if self.locations.ssl:
            data["keyword"] = self.connections.keyword
        self.write(data)

    def post(self):
        payload = self.json
        try:
            if self.locations.ssl and isinstance(payload, dict) and "keyword" in payload and "rules" not in payload:
                self.connections.set_keyword(payload["keyword"])
            else:
                self.locations.update(payload)
                self.connections.reconnect()
        except ValueError as error:
            self.set_status(400)
            self.write({"error": str(error)})
            return
        self.get()


def history_exports(record):
    if not isinstance(record, http.HTTPFlow):
        return {}
    names = ["raw_request", "raw_response", "curl", "httpie"]
    if record.websocket and record.request and record.response:
        names.append("raw")
    result = {}
    for name in names:
        try:
            content = export.formats[name](record)
        except exceptions.CommandError:
            continue
        content = strutils.always_bytes(content, "utf8", "surrogateescape")
        result[name] = strutils.always_str(content, "utf8", "backslashreplace")
    return result


def history_records(contents):
    records = []
    for record in io.FlowReader(BytesIO(contents)).stream():
        data = connection_json(record, app.flow_to_json(record))
        if isinstance(record, http.HTTPFlow):
            for side in ("request", "response"):
                message = getattr(record, side)
                if message is not None:
                    data[side]["body"] = message.get_text(strict=False)
            data["exports"] = history_exports(record)
        messages = getattr(record, "messages", ())
        if isinstance(record, http.HTTPFlow) and record.websocket:
            messages = record.websocket.messages
        if messages:
            data["messages"] = [
                {"time": message.timestamp, "from_client": message.from_client,
                 "text": message.content.decode("utf8", "backslashreplace")} for message in messages
            ]
        records.append(data)
    return records


class DeskDump(app.DumpFlows):
    def get(self):
        expr = self.get_argument("filter", "")
        if not expr:
            self.request.arguments.pop("filter", None)
        else:
            self.request.arguments["filter"] = [desk_filter(expr).encode()]
        super().get()
        self.set_header("Content-Disposition", f'attachment; filename="{datetime.now():%Y%m%d_%H%M%S}.mitm"')

    async def post(self):
        self.set_header("Cache-Control", "no-store")
        try:
            records = await asyncio.to_thread(history_records, self.filecontents)
        except (exceptions.FlowReadException, ValueError, KeyError, TypeError, AttributeError, IndexError):
            self.set_status(400)
            self.set_header("Content-Type", "text/plain; charset=utf-8")
            self.finish("无法读取抓包文件。请选择完整的 .mitm 文件。实时记录未受影响。")
            return
        filename = self.request.files["file"][0].filename if "file" in self.request.files else "flows"
        template = Template((Path(__file__).parent / "web/templates/history.html").read_bytes())
        self.write(await asyncio.to_thread(template.generate, filename=filename, records=records))


def desk_filter(expr):
    if re.fullmatch(r"[\w.:-]+", expr):
        return f"~u {expr} | (~meta ^catchall_bytes: & (~comment {expr} | ~dst {expr}))"
    return expr


def replay_flow(master, original):
    error = master.addons.get("clientplayback").check(original)
    if error:
        raise ValueError(error)
    replay = original.copy()
    replay._backup = None
    replay.timestamp_created = time.time()
    replay.request.timestamp_start = replay.request.timestamp_end = replay.timestamp_created
    replay.response = replay.error = None
    master.commands.call("replay.client", [replay])
    return replay.id


class DeskReplay(app.RequestHandler):
    def post(self, flow_id):
        try:
            self.write(replay_flow(self.master, self.flow))
        except ValueError as error:
            raise app.APIError(400, str(error)) from error


class DeskFlows(app.Flows):
    def get(self):
        self.write([connection_json(record, app.flow_to_json(record)) for record in self.view])


class DeskUpdates(app.ClientConnection):
    def _broadcast_flow(self, event_type, record, flow_json):
        super()._broadcast_flow(event_type, record, connection_json(record, flow_json))

    def update_filter(self, name, expr):
        super().update_filter(name, desk_filter(expr))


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
        contentviews.add(RequestJSONView)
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
        master.app.add_handlers(r".*", [
            (r"/", DeskIndex), (r"/flows(?:\.json)?", DeskFlows), (r"/updates", DeskUpdates),
            (r"/flows/dump", DeskDump),
            (r"/flows/(?P<flow_id>[0-9a-f\-]+)/replay", DeskReplay),
            (r"/((?:ssl-tab|breakpoint-editor|history|navigator|block-list|find-session|find-worker)\.js)", TabScript),
            (r"/breakpoints", BreakpointConfig),
            (r"/ssl-config", LocationConfig, {"connections": self, "settings": self.ssl}),
            (r"/block-list", LocationConfig, {"connections": self, "settings": self.blocks}),
        ])
        master.options.update(web_columns=["icon", "path", "method", "status", "size", "time", "timestamp", "comment"])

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
