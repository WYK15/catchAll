import re

from mitmproxy import contentviews
from mitmproxy.tools.web import app

from . import resources
from .handlers.flows import DeskFlows, DeskReplay, DeskUpdates, RequestJSONView
from .handlers.history import DeskDump
from .handlers.pairing import DeskPairing
from .handlers.rules import BreakpointConfig, LocationConfig


class DeskIndex(app.IndexHandler):
    def render_string(self, template_name, **kwargs):
        page = super().render_string(template_name, **kwargs)
        style = b"<style>" + resources.stylesheet() + b"</style>"
        script = b'<script type="module" src="/ssl-tab.js" data-catchall data-xsrf="' + self.xsrf_token + b'"></script>'
        return page.replace(b"</head>", style + script + b"</head>")


class TabScript(app.RequestHandler):
    def get(self, filename):
        self.set_header("Content-Type", "text/javascript; charset=utf-8")
        self.write(resources.script(filename))


def install_routes(master, connections):
    contentviews.add(RequestJSONView)
    scripts = "|".join(map(re.escape, resources.SCRIPTS))
    master.app.add_handlers(r".*", [
        (r"/", DeskIndex), (r"/flows(?:\.json)?", DeskFlows), (r"/updates", DeskUpdates),
        (r"/flows/dump", DeskDump),
        (r"/flows/(?P<flow_id>[0-9a-f\-]+)/replay", DeskReplay),
        (f"/({scripts})", TabScript),
        (r"/breakpoints", BreakpointConfig),
        (r"/pairing-config", DeskPairing),
        (r"/ssl-config", LocationConfig, {"connections": connections, "settings": connections.ssl}),
        (r"/block-list", LocationConfig, {"connections": connections, "settings": connections.blocks}),
    ])
    master.options.update(web_columns=["icon", "path", "method", "status", "size", "time", "timestamp", "comment"])
