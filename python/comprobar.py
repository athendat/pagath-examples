"""Offline checks of the example code: no credentials and no network.

It runs the receiver with signed webhooks, and the journey and the payer's return against a fake Pagath
(an httpx transport that answers in memory). The secrets are generated here.
"""
import base64
import contextlib
import io
import json
import logging
import os
import threading
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http.server import ThreadingHTTPServer

import httpx
from standardwebhooks import Webhook

from pagath import Client, Environment, WebhookVerifier

import receptor
import recorrido
import retorno

PAYMENT = (
    b'{"schemaVersion":"v1","eventId":"event-1","eventType":"payment.succeeded",'
    b'"timestamp":"2026-11-16T12:00:00Z","data":{"orderId":"order-1","reference":"sale-1",'
    b'"gateway":"qvapay","amount":1.00,"currency":"CUP","paymentStatus":"paid"}}'
)


def post(url: str, body: bytes, headers: dict[str, str]) -> int:
    request = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return int(response.status)
    except urllib.error.HTTPError as error:
        return error.code


def signed(secret: str, body: bytes, event_id: str = "event-1", at: datetime | None = None) -> dict[str, str]:
    moment = at or datetime.now(UTC)
    return {
        "webhook-id": event_id,
        "webhook-timestamp": str(int(moment.timestamp())),
        "webhook-signature": Webhook(secret).sign(event_id, moment, body),
    }


def check_receiver() -> None:
    secret = "whsec_" + base64.b64encode(os.urandom(24)).decode()
    wrong = "whsec_" + base64.b64encode(os.urandom(24)).decode()
    server = ThreadingHTTPServer(("127.0.0.1", 0), receptor.make_handler(WebhookVerifier(secret)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}{receptor.PATH}"
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            assert post(url, PAYMENT, signed(secret, PAYMENT)) == 204, "firma correcta"
            assert post(url, PAYMENT, signed(secret, PAYMENT)) == 204, "entrega repetida"
            assert post(url, PAYMENT, signed(wrong, PAYMENT)) == 400, "firma de otro secreto"
            tampered = PAYMENT.replace(b"1.00", b"9.00")
            assert post(url, tampered, signed(secret, PAYMENT)) == 400, "cuerpo alterado"
            old = datetime.now(UTC) - timedelta(minutes=10)
            assert post(url, PAYMENT, signed(secret, PAYMENT, at=old)) == 400, "marca de tiempo antigua"
            assert post(url, PAYMENT, {}) == 400, "sin cabeceras de firma"
            assert post(url.replace(receptor.PATH, "/otra"), PAYMENT, signed(secret, PAYMENT)) == 404
    finally:
        server.shutdown()
        server.server_close()
    lines = output.getvalue().splitlines()
    assert lines.count("Orden sale-1: paid") == 1, "el efecto debe aplicarse una sola vez"
    print("Receptor: firma correcta, repetida, incorrecta, alterada y antigua comprobadas.")


class FakePagath:
    """Answers the token, gateways and order requests in memory and records the order POSTs."""

    def __init__(self, gateway_data: list[dict[str, object]], post_status: int = 201) -> None:
        self.gateway_data = gateway_data
        self.post_status = post_status
        self.posts: list[dict[str, object]] = []

    def order(self) -> dict[str, object]:
        return {
            "id": "o-1", "reference": "REF-1", "gateway": "fake", "amount": 1.0, "currency": "CUP",
            "creationStatus": "created", "paymentStatus": "pending", "createdAt": "2026-11-01T12:00:00Z",
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "token_type": "Bearer", "expires_in": 3600})
        if path == "/v1/payments/gateways":
            return httpx.Response(200, json={"gateways": [{
                "gateway": "fake", "displayName": "Fake", "currencies": ["CUP"],
                "capabilities": {}, "gatewayData": self.gateway_data,
            }]})
        if request.method == "POST" and path == "/v1/payments/order":
            self.posts.append(json.loads(request.content, parse_float=Decimal))
            if self.post_status == 201:
                return httpx.Response(201, json=self.order())
            return httpx.Response(self.post_status)
        if path in ("/v1/payments/order/o-1", "/v1/payments/order/by-reference/REF-1"):
            return httpx.Response(200, json=self.order())
        return httpx.Response(404)


def journey(fake: FakePagath, env: dict[str, str]) -> str:
    client = Client(
        environment=Environment.SANDBOX, client_id="id", client_secret="secret",
        http_client=httpx.Client(transport=httpx.MockTransport(fake)),
    )
    output = io.StringIO()
    with client, contextlib.redirect_stdout(output):
        recorrido.run(client, env)
    return output.getvalue()


def check_journey() -> None:
    base = {"PAGATH_REFERENCE": "REF-1"}

    fake = FakePagath(gateway_data=[])
    text = journey(fake, base)
    assert len(fake.posts) == 1 and "gatewayData" not in fake.posts[0] and "currency" not in fake.posts[0]
    assert fake.posts[0]["amount"] == Decimal("1.00")
    assert "pago pending" in text

    fake = FakePagath(gateway_data=[{"name": "phone", "type": "phone", "required": True}])
    journey(fake, {**base, "PAGATH_PHONE": "5355555555", "PAGATH_CURRENCY": "CUP"})
    assert fake.posts[0]["gatewayData"] == {"phone": "5355555555"} and fake.posts[0]["currency"] == "CUP"

    # A 504 on the POST: unknown outcome. The journey queries by reference and never repeats the POST.
    fake = FakePagath(gateway_data=[], post_status=504)
    text = journey(fake, base)
    assert len(fake.posts) == 1, "no debe repetir el POST"
    assert "se consulta por su referencia" in text and "pago pending" in text
    print("Recorrido: orden creada, teléfono solo si la pasarela lo declara y POST incierto resuelto sin repetirlo.")


def check_payer_return() -> None:
    calls: list[str] = []
    answers = {"complete": 200, "cancel": 200}

    def pagath(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "token_type": "Bearer", "expires_in": 3600})
        action = request.url.path.removeprefix("/v1/payments/order/o-1/")
        calls.append(action)
        if answers[action] != 200:
            return httpx.Response(answers[action], json={"status": answers[action], "code": "gateway_unavailable"})
        paid = "paid" if action == "complete" else "canceled"
        return httpx.Response(200, json={**FakePagath(gateway_data=[]).order(), "paymentStatus": paid})

    with Client(
        environment=Environment.SANDBOX, client_id="id", client_secret="secret",
        http_client=httpx.Client(transport=httpx.MockTransport(pagath)),
    ) as client:
        app = retorno.make_app(client, {"o-1": "REF-1"})
        app.logger.setLevel(logging.CRITICAL)
        web = app.test_client()

        def visit(query: str) -> tuple[int, str | None]:
            response = web.get(f"/pedidos/volver?{query}")
            return response.status_code, response.headers.get("Location")

        page = (302, "/pedidos/REF-1")
        assert visit("orderId=o-1&payerReturn=return") == page and calls == ["complete"]
        assert visit("orderId=o-1&payerReturn=cancel") == page and calls == ["complete", "cancel"]
        assert visit("orderId=o-1") == page and len(calls) == 2, "sin payerReturn no se llama a Pagath"
        assert visit("orderId=otra&payerReturn=return") == (404, None) and len(calls) == 2
        answers["complete"] = 502
        assert visit("orderId=o-1&payerReturn=return") == page and len(calls) == 3, "un 502 no rompe la redirección"
    print("Retorno: completa, cancela, rechaza una orden ajena y redirige aunque Pagath falle.")


if __name__ == "__main__":
    check_receiver()
    check_journey()
    check_payer_return()
    print("Comprobaciones correctas.")
