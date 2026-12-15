"""Sandbox journey with pagath-sdk: list the gateways, create an order for 1.00 and query it."""
import os
import sys
from collections.abc import Mapping
from decimal import Decimal

from pagath import (
    Client,
    Environment,
    Order,
    PagathError,
    PagathNotFoundError,
    PagathOutcomeUnknownError,
    PagathValidationError,
)


def required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise SystemExit(f"Falta {name}.")
    return value


def create_or_recover(client: Client, env: Mapping[str, str]) -> Order:
    """Create the order. If the outcome is unknown, look it up by reference; never repeat blindly."""
    gateways = client.gateways.list()
    for gateway in gateways:
        print(f"Pasarela disponible: {gateway.gateway} ({gateway.display_name}), monedas: {', '.join(gateway.currencies)}")
    if not gateways:
        raise SystemExit("Tu aplicación no tiene pasarelas disponibles.")

    # By default, the first available gateway.
    name = env.get("PAGATH_GATEWAY") or gateways[0].gateway
    selected = next((g for g in gateways if g.gateway == name), None)
    if selected is None or selected.gateway is None:
        raise SystemExit("La pasarela no está disponible para esta aplicación.")

    # The order number is chosen and known before sending: it is how the order is found again.
    reference = required(env, "PAGATH_REFERENCE")
    # The phone is sent only if the chosen gateway declares it in its gateway_data (EnZona does not).
    gateway_data = None
    if any(field.name == "phone" for field in selected.gateway_data):
        gateway_data = {"phone": required(env, "PAGATH_PHONE")}

    print(f"Referencia de la orden: {reference}")
    try:
        created = client.orders.create(
            reference=reference,
            gateway=selected.gateway,
            amount=Decimal("1.00"),  # Minimum amount: the Transfermóvil sandbox charges for real. Never a float.
            # With several currencies, choose one in PAGATH_CURRENCY; with one, it can be omitted.
            currency=env.get("PAGATH_CURRENCY") or None,
            gateway_data=gateway_data,
        )
    except PagathOutcomeUnknownError:
        # Pagath may have created the order: query it by reference before doing anything else.
        print("No se sabe si Pagath creó la orden; se consulta por su referencia.")
        try:
            return client.orders.get_by_reference(reference)
        except PagathNotFoundError:
            raise SystemExit(
                "Pagath aún no tiene la orden. Si repites, usa la misma PAGATH_REFERENCE, nunca otra."
            ) from None
    except PagathValidationError as invalid:
        if invalid.problem is not None:
            for field in invalid.problem.errors:
                print(f"Campo inválido {field.pointer}: {field.detail}")
        raise SystemExit(f"Solicitud inválida ({invalid.code}).") from None

    order = created.resource
    print(f"Creación: {created.outcome}; id: {order.id}")
    if order.link:
        print(f"URL de la pasarela: {order.link}")
    if order.qr_code:
        print(f"QR de pago: {order.qr_code}")
    return order


def run(client: Client, env: Mapping[str, str]) -> None:
    order = create_or_recover(client, env)
    current = client.orders.get(order.id)
    print(
        f"Orden {current.id}: pasarela {current.gateway}, importe {current.amount} {current.currency}, "
        f"creación {current.creation_status}, pago {current.payment_status}"
    )


def main() -> None:
    env = os.environ
    client_id = required(env, "PAGATH_CLIENT_ID")
    client_secret = required(env, "PAGATH_CLIENT_SECRET")
    # `with` closes the connections when done. In a server, create the client once per process.
    with Client(
        environment=Environment.SANDBOX,
        client_id=client_id,
        client_secret=client_secret,
        scopes=["payments:read", "payments:write"],
    ) as client:
        try:
            run(client, env)
        except PagathError as error:
            print(f"Pagath respondió con un error: {error.code} (estado {error.status}, operación {error.operation}).", file=sys.stderr)
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
