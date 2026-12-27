import json
import re

from mitmproxy import http
from mitmproxy.contentviews._view_json import JSONContentview
from mitmproxy.tools.web import app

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
