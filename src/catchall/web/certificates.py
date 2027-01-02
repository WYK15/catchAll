import io

import segno
from mitmproxy.tools.web import app

from catchall.config import DEMO_HOST


class CertificateQR(app.RequestHandler):
    def get(self):
        image = io.BytesIO()
        segno.make(f"http://{DEMO_HOST}/ssl", micro=False).save(image, kind="png", scale=5)
        self.set_header("Content-Type", "image/png")
        self.write(image.getvalue())
