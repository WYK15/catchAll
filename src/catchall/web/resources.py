"""Only explicitly exposed scripts can be served by the desk."""
from importlib.resources import files

ROOT = files("catchall.web")
SCRIPTS = {
    "ssl-tab.js": "js/app.js",
    "find-worker.js": "workers/search-worker.js",
    "block-list.js": "js/block-list.js",
    "breakpoint-editor.js": "js/breakpoint-editor.js",
    "find-session.js": "js/find-session.js",
    "history.js": "js/history.js",
    "navigator.js": "js/navigator.js",
    "recording.js": "js/recording.js",
    "rule-editor.js": "js/rule-editor.js",
    "splitter.js": "js/splitter.js",
    "ssl.js": "js/ssl.js",
    "toolbar.js": "js/toolbar.js",
}


def template(name):
    return ROOT.joinpath("templates", name).read_bytes()


def script(name):
    return ROOT.joinpath("static", SCRIPTS[name]).read_bytes()


def stylesheet():
    return b"\n".join(ROOT.joinpath("static", "css", name).read_bytes()
                      for name in ("table.css", "rules.css", "desk.css"))
