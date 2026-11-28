"""Receptor de demostración detrás de un proxy HTTPS."""
import base64
import hashlib
import hmac
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer


def verificar(raw, headers, secret, now=None):
    try:
        if not secret.startswith('whsec_'):
            return False
        event_id = headers['webhook-id']
        timestamp = headers['webhook-timestamp']
        if abs((time.time() if now is None else now) - int(timestamp)) > 300:
            return False
        key = base64.b64decode(secret[6:], validate=True)
        if not key:
            return False
        signed = event_id.encode() + b'.' + timestamp.encode('ascii') + b'.' + raw
        digest = hmac.new(key, signed, hashlib.sha256).digest()
        expected = base64.b64encode(digest).decode('ascii')
        return any(
            hmac.compare_digest(part[3:], expected)
            for part in headers['webhook-signature'].split()
            if part.startswith('v1,')
        )
    except (KeyError, TypeError, ValueError, UnicodeError):
        return False


class Receptor(BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        if not verificar(raw, self.headers, os.environ['PAGATH_WEBHOOK_SECRET']):
            self.send_response(401)
            self.end_headers()
            return
        try:
            event = json.loads(raw)
            if event['eventId'] != self.headers['webhook-id']:
                raise ValueError('eventId no coincide')
        except (ValueError, KeyError, TypeError):
            self.send_response(400)
            self.end_headers()
            return
        print(json.dumps(event, ensure_ascii=False), flush=True)
        self.send_response(204)
        self.end_headers()


if __name__ == '__main__':
    HTTPServer(('127.0.0.1', 8080), Receptor).serve_forever()
