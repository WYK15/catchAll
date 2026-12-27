import asyncio
import json
import re
from datetime import datetime
from io import BytesIO
from pathlib import Path

from mitmproxy import contentviews, exceptions, http, io
from mitmproxy.addons import export
from mitmproxy.contentviews._view_json import JSONContentview
from mitmproxy.tools.web import app
from mitmproxy.utils import strutils
from tornado.template import Template

from catchall.engine.replay import replay_flow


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
        self.write((Path(__file__).parent / "static/js" / filename).read_bytes())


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
        template = Template((Path(__file__).parent / "templates/history.html").read_bytes())
        self.write(await asyncio.to_thread(template.generate, filename=filename, records=records))


def desk_filter(expr):
    if re.fullmatch(r"[\w.:-]+", expr):
        return f"~u {expr} | (~meta ^catchall_bytes: & (~comment {expr} | ~dst {expr}))"
    return expr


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


def install_routes(master, connections):
    contentviews.add(RequestJSONView)
    master.app.add_handlers(r".*", [
        (r"/", DeskIndex), (r"/flows(?:\.json)?", DeskFlows), (r"/updates", DeskUpdates),
        (r"/flows/dump", DeskDump),
        (r"/flows/(?P<flow_id>[0-9a-f\-]+)/replay", DeskReplay),
        (r"/((?:ssl-tab|breakpoint-editor|history|navigator|block-list|find-session|find-worker)\.js)", TabScript),
        (r"/breakpoints", BreakpointConfig),
        (r"/ssl-config", LocationConfig, {"connections": connections, "settings": connections.ssl}),
        (r"/block-list", LocationConfig, {"connections": connections, "settings": connections.blocks}),
    ])
    master.options.update(web_columns=["icon", "path", "method", "status", "size", "time", "timestamp", "comment"])
