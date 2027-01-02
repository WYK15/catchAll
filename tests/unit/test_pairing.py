"""Exercise the pairing boundary and certificate DNS/HTTP hooks with synthetic data."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from mitmproxy import certs, dns, http
from tornado.testing import AsyncHTTPTestCase
from tornado.web import Application

from catchall.config import DEMO, DEMO_HOST
from catchall.engine.capture import CaptureDesk
from catchall.web.handlers.pairing import ADDRESS, ORIGIN, DeskPairing, PairingHandler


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


class DeskPairingTests(AsyncHTTPTestCase):
    def get_app(self):
        desk = SimpleNamespace(
            qr="ZmFrZQ==",
            config=lambda: {"qr": "ZmFrZQ==", "endpoint": "127.0.0.1:51820", "webUrl": "http://127.0.0.1:18765/"},
        )
        self.addons = SimpleNamespace(get=lambda name: desk if name == "keyworddesk" else None)
        master = SimpleNamespace(addons=self.addons)
        app = Application(
            [(r"/pairing-config", DeskPairing)],
            cookie_secret="test",
            auth_cookie_name=lambda: "auth",
            is_valid_password=lambda password: True,
            log_function=lambda handler: None,
        )
        app.master = master
        return app

    def test_pairing_config_boundary(self):
        blocked = self.fetch("/pairing-config", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(blocked.code, 403)
        self.assertEqual(blocked.headers["Cache-Control"], "no-store")

        ok = self.fetch("/pairing-config", headers={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(ok.code, 200)
        self.assertEqual(ok.headers["Cache-Control"], "no-store")
        self.assertEqual(ok.headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(ok.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(ok.headers["X-Frame-Options"], "DENY")
        self.assertEqual(json.loads(ok.body), {"qr": "ZmFrZQ==", "endpoint": "127.0.0.1:51820"})


class DemoHostTests(TestCase):
    def _dns_flow(self, name, qtype):
        req = dns.DNSMessage(
            timestamp=0, id=1, query=True, op_code=0, authoritative_answer=False,
            truncation=False, recursion_desired=True, recursion_available=False,
            reserved=0, response_code=0,
            questions=[dns.Question(name=name, type=qtype, class_=dns.classes.IN)],
            answers=[], authorities=[], additionals=[],
        )
        flow = Mock(spec=dns.DNSFlow)
        flow.request = req
        flow.response = None
        flow.error = None
        return flow

    def test_dns_resolution_for_demo_host(self):
        desk = CaptureDesk(Path("."), [DEMO], [f"{DEMO}/32"], "127.0.0.1", False)
        a_flow = self._dns_flow(DEMO_HOST, dns.types.A)
        desk.dns_request(a_flow)
        self.assertIsNotNone(a_flow.response)
        self.assertEqual(str(a_flow.response.answers[0].ipv4_address), DEMO)

        aaaa_flow = self._dns_flow(DEMO_HOST.upper() + ".", dns.types.AAAA)
        desk.dns_request(aaaa_flow)
        self.assertIsNotNone(aaaa_flow.response)
        self.assertEqual(aaaa_flow.response.answers, [])

        other_flow = self._dns_flow("example.com", dns.types.A)
        desk.dns_request(other_flow)
        self.assertIsNone(other_flow.response)

    def test_cert_served_on_ca_cer_and_ssl(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            certs.CertStore.from_store(state, "mitmproxy", 2048)
            desk = CaptureDesk(state, [DEMO], [f"{DEMO}/32"], "127.0.0.1", False)
            bodies = []
            for path in ("/ssl", "/cer"):
                req = http.Request.make("GET", f"http://{DEMO}{path}")
                req.host = DEMO
                flow = Mock(spec=http.HTTPFlow)
                flow.request = req
                flow.response = None
                flow.error = None
                flow.intercepted = False
                asyncio.run(desk.request(flow))
                self.assertEqual(flow.response.status_code, 200)
                self.assertEqual(flow.response.headers["Content-Type"], "application/x-x509-ca-cert")
                self.assertEqual(flow.response.headers["Content-Disposition"], 'attachment; filename="catchall.cer"')
                bodies.append(flow.response.content)
            self.assertEqual(bodies[0], bodies[1])
