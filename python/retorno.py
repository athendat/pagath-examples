"""Recorrido con una pasarela que redirige: crea la orden, recibe al pagador cuando vuelve y la completa o la cancela.

Guía: https://docs.pagath.cu/guias/completar-pago/
"""
import os
from collections.abc import Mapping
from decimal import Decimal

from flask import Flask, abort, redirect, request
from werkzeug.wrappers import Response

from pagath import Client, Environment, PagathError

from recorrido import required


def make_app(client: Client, purchases: Mapping[str, str]) -> Flask:
    """La ruta de retorno. `purchases` dice de qué pedido es cada orden de Pagath.

    En producción es tu base de datos, y ahí compruebas también que el pedido es del cliente de la sesión.
    """
    app = Flask(__name__)
    app.logger.setLevel("INFO")

    @app.get("/pedidos/volver")
    def payer_return() -> Response:
        order_id = request.args.get("orderId", "")
        reference = purchases.get(order_id)
        if reference is None:
            abort(404)

        try:
            if request.args.get("payerReturn") == "return":
                completed = client.orders.complete(order_id)
                # Entrega solo si es `paid`, y una sola vez: el webhook también te avisará.
                app.logger.info("Completar %s: %s", reference, completed.resource.payment_status)
            elif request.args.get("payerReturn") == "cancel":
                canceled = client.orders.cancel(order_id)
                app.logger.info("Cancelar %s: %s", reference, canceled.resource.payment_status)
        except PagathError as error:
            # El pedido sigue pendiente: lo resolverá tu repaso periódico.
            app.logger.error("Pagath no confirmó la operación de %s: %s", reference, error)

        return redirect(f"/pedidos/{reference}")

    return app


def main() -> None:
    env = os.environ
    port = int(env.get("PORT") or "8080")
    with Client(
        environment=Environment.SANDBOX,
        client_id=required(env, "PAGATH_CLIENT_ID"),
        client_secret=required(env, "PAGATH_CLIENT_SECRET"),
        scopes=["payments:read", "payments:write"],
    ) as client:
        created = client.orders.create(
            gateway="enzona-emulada",  # En producción, "enzona".
            reference=required(env, "PAGATH_REFERENCE"),
            amount=Decimal("10.00"),  # Terminado en .00, la pasarela emulada espera al pagador.
            return_url=f"http://localhost:{port}/pedidos/volver",
        )
        order = created.resource
        print(f"Orden {order.id}. Abre esta dirección para pagar: {order.payment_page_url or order.link}", flush=True)
        make_app(client, {order.id: order.reference}).run(host="localhost", port=port)


if __name__ == "__main__":
    main()
