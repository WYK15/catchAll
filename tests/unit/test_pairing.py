"""Exercise the pairing boundary on a random loopback port with a synthetic desk."""
from unittest.mock import Mock

from tornado.testing import AsyncHTTPTestCase
from tornado.web import Application

from catchall.web.handlers.pairing import ADDRESS, ORIGIN, PairingHandler


class PairingTests(AsyncHTTPTestCase):
    def get_app(self):
        self.desk = Mock()
        self.desk.config.return_value = {"keyword": "example"}
        return Application([(r"/.*", PairingHandler, dict(desk=self.desk, prefix="/example/"))],
                           log_function=lambda handler: None)

    def test_host_and_origin(self):
        self.assertEqual(self.fetch("/example/config").code, 404)
        headers = {"Host": ADDRESS, "Content-Type": "application/json"}
        for origin in ("", "http://example.test", ORIGIN):
            headers["Origin"] = origin
            response = self.fetch("/example/config", method="POST", headers=headers,
                                  body='{"keyword":" example "}')
            self.assertEqual(response.code, 200 if origin == ORIGIN else 403)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.desk.connections.set_keyword.assert_called_once_with("example")
