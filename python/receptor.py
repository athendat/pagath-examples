"""Pagath webhook receiver with the standard library: verifies the signature over the raw body."""
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pagath import (
    PagathUnsupportedSchemaVersionError,
    PagathWebhookVerificationError,
    PaymentEvent,
    RefundEvent,
    UnknownEvent,
    WebhookVerifier,
)

PATH = "/webhooks/pagath"
MAX_BODY = 1024 * 1024


class EventLog:
    """Demo for a single process. In production, store the event id and the business change in one transaction."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seen: set[str] = set()

    def first_time(self, event_id: str) -> bool:
        with self._lock:
            if event_id in self._seen:
                return False
            self._seen.add(event_id)
            return True


def make_handler(verifier: WebhookVerifier) -> type[BaseHTTPRequestHandler]:
    events = EventLog()

    class Receiver(BaseHTTPRequestHandler):
        def _reply(self, status: int) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:
            if self.path != PATH:
                self._reply(404)
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self._reply(400)
                return
            # The original bytes are what is signed: do not decode or re-serialize the JSON.
            body = self.rfile.read(length)
            try:
                event = verifier.verify(body, self.headers)
            except (PagathWebhookVerificationError, PagathUnsupportedSchemaVersionError):
                self._reply(400)  # Invalid signature or malformed body: do not process it.
                return

            print(f"Webhook verificado {event.event_id}: {event.event_type}", flush=True)
            # A retry arrives with the same event id: acknowledge it without repeating the effect.
            if events.first_time(event.event_id):
                match event:
                    case PaymentEvent():
                        print(f"Orden {event.data.reference}: {event.data.payment_status}", flush=True)
                    case RefundEvent():
                        print(
                            f"Devolución {event.data.refund_id} de la orden {event.data.reference}: "
                            f"{event.data.refund_status}",
                            flush=True,
                        )
                    case UnknownEvent():
                        print("Tipo de evento que este SDK no conoce.", flush=True)
            self._reply(204)  # Reply 2xx only after the event is stored.

        def log_message(self, format: str, *args: object) -> None:
            pass  # No access log: it would repeat request lines, not needed here.

    return Receiver


def main() -> None:
    secret = os.environ.get("PAGATH_WEBHOOK_SECRET")
    if not secret:
        raise SystemExit("Falta PAGATH_WEBHOOK_SECRET.")
    verifier = WebhookVerifier(secret)
    port = int(os.environ.get("PORT") or "8080")
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(verifier))
    print(f"Receptor: http://127.0.0.1:{port}{PATH}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
