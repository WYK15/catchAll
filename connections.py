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
from mitmproxy.contentviews._view_json import JSONContentview
from mitmproxy.proxy import commands, events, layers
from mitmproxy.proxy.layer import NextLayer
from mitmproxy.tools.web import app
from tornado.template import Template
from rule_store import load_rules, save_rules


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
        self.write(Path(__file__).with_name(filename).read_bytes())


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
                "action": "set", "rules": payload.get("rules"), "version": payload.get("version"),
            }))
        except ValueError as error:
            self.set_status(400)
            self.write({"error": str(error)})


class SslConfig(app.RequestHandler):
    def initialize(self, connections):
        self.connections = connections

    def get(self):
        self.set_header("Cache-Control", "no-store")
        self.write({"keyword": self.connections.keyword, "rules": self.connections.rules,
                    "version": self.connections.version})

    def post(self):
        payload = self.json
        try:
            if not isinstance(payload, dict):
                raise ValueError("SSL 规则格式有误。")
            if "rules" in payload:
                if payload.get("version") != self.connections.version:
                    raise ValueError("SSL 规则已在其他窗口更新，请重新编辑。")
                self.connections.set_rules(payload["rules"])
            else:
                self.connections.set_keyword(payload.get("keyword"))
        except ValueError as error:
            self.set_status(400)
            self.write({"error": str(error)})
            return
        self.get()


def history_records(contents):
    records = []
    for record in io.FlowReader(BytesIO(contents)).stream():
        data = connection_json(record, app.flow_to_json(record))
        if isinstance(record, http.HTTPFlow):
            data["url"] = record.request.pretty_url
            for side in ("request", "response"):
                message = getattr(record, side)
                if message is not None:
                    data[side]["body"] = message.get_text(strict=False)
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
        template = Template(Path(__file__).with_name("history.html").read_bytes())
        self.write(await asyncio.to_thread(template.generate, filename=filename, records=records))


def desk_filter(expr):
    if re.fullmatch(r"[\w.:-]+", expr):
        return f"~u {expr} | (~meta ^catchall_bytes: & (~comment {expr} | ~dst {expr}))"
    return expr


class DeskReplay(app.RequestHandler):
    def post(self, flow_id):
        original = self.flow
        error = self.master.addons.get("clientplayback").check(original)
        if error:
            raise app.APIError(400, error)
        replay = original.copy()
        replay._backup = None
        replay.timestamp_created = time.time()
        replay.request.timestamp_start = replay.request.timestamp_end = replay.timestamp_created
        replay.response = replay.error = None
        self.master.commands.call("replay.client", [replay])
        self.write(replay.id)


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
        if error:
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
        self.rules_path = Path(self.options.confdir) / "ssl-rules.json"
        self.rules = []
        self.version = 0
        self.enabled_keywords = frozenset()
        self.active = {}
        self.set_rules(load_rules(self.rules_path, []), persist=False)
        master.app.add_handlers(r".*", [
            (r"/", DeskIndex), (r"/flows(?:\.json)?", DeskFlows), (r"/updates", DeskUpdates),
            (r"/flows/dump", DeskDump),
            (r"/flows/(?P<flow_id>[0-9a-f\-]+)/replay", DeskReplay),
            (r"/((?:ssl-tab|breakpoint-editor|history)\.js)", TabScript),
            (r"/breakpoints", BreakpointConfig), (r"/ssl-config", SslConfig, {"connections": self}),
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
        return self.recording() and record not in self.skipped and self.matches_breakpoint(record)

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
        if "*" in self.enabled_keywords:
            return "*"
        if len(self.enabled_keywords) <= 1:
            return next(iter(self.enabled_keywords), "")
        return None

    def matches(self, host, address):
        host = (host or "").lower()
        address = address.lower()
        return any(key == "*" or key in host or key in address for key in self.enabled_keywords)

    def set_keyword(self, keyword):
        self.set_rules([] if keyword == "" else [{"keyword": keyword, "enabled": True}])

    def set_rules(self, items, *, persist=True):
        if not isinstance(items, list):
            raise ValueError("SSL 规则格式有误。")
        rules = []
        seen = set()
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("enabled"), bool):
                raise ValueError("SSL 规则格式有误。")
            keyword = item.get("keyword")
            if not isinstance(keyword, str) or not re.fullmatch(r"\*|[a-zA-Z0-9._-]{1,253}", keyword):
                raise ValueError("请输入域名或 IPv4 关键词，或单独输入 * 以匹配全部。")
            keyword = keyword.lower()
            if keyword in seen:
                raise ValueError("该规则已存在。")
            seen.add(keyword)
            rules.append({"keyword": keyword, "enabled": item["enabled"]})
        if rules == self.rules:
            return
        if persist:
            save_rules(self.rules_path, rules)
        self.rules = rules
        self.version += 1
        self.enabled_keywords = frozenset(rule["keyword"] for rule in rules if rule["enabled"])
        for client_id, entry in self.active.items():
            client = entry.record.client_conn
            if entry.decrypt is None or entry.decrypt == self.matches(client.sni, entry.record.server_conn.address[0]):
                continue
            handler = self.handlers[client_id]
            if client in handler.transports:
                handler.close_connection(client)
                entry.decrypt = None

    def tls_clienthello(self, data):
        decrypt = self.matches(data.client_hello.sni, data.context.server.address[0])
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
