import asyncio
from datetime import datetime
from io import BytesIO

from mitmproxy import exceptions, http, io
from mitmproxy.addons import export
from mitmproxy.tools.web import app
from mitmproxy.utils import strutils
from tornado.template import Template

from .. import resources
from .flows import connection_json, desk_filter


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
        template = Template(resources.template("history.html"))
        self.write(await asyncio.to_thread(template.generate, filename=filename, records=records))
