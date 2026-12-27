from mitmproxy.tools.web import app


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
