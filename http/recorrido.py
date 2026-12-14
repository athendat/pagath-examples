"""Recorrido de sandbox desde un servidor con Python 3."""
import base64
import json
import os
import sys
import urllib.parse
import urllib.request


def send_request(url, method='GET', body=None, headers=None):
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def get_token(scopes):
    token_url = os.environ.get(
        'PAGATH_TOKEN_URL', 'https://auth-sandbox.pagath.cu/oauth/token'
    )
    credentials = (
        os.environ['PAGATH_CLIENT_ID'] + ':' + os.environ['PAGATH_CLIENT_SECRET']
    ).encode()
    auth = 'Basic ' + base64.b64encode(credentials).decode()
    form = urllib.parse.urlencode({
        'grant_type': 'client_credentials',
        'scope': scopes,
    }).encode()
    token_response = send_request(token_url, 'POST', form, {
        'Authorization': auth,
        'Content-Type': 'application/x-www-form-urlencoded',
    })
    return token_response['access_token']


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] != 'token' or len(sys.argv) != 3:
            raise SystemExit('Uso: recorrido.py [token "permisos separados por espacios"]')
        print(get_token(sys.argv[2]))
        return
    api = os.environ.get('PAGATH_API_URL', 'https://sandbox.pagath.cu').rstrip('/')
    headers = {'Authorization': 'Bearer ' + get_token('payments:read payments:write')}
    gateways = send_request(api + '/v1/payments/gateways', headers=headers)
    print('Pasarelas disponibles:', json.dumps(gateways, ensure_ascii=False))
    by_name = {g['gateway']: g for g in gateways['gateways']}
    available = list(by_name)
    gateway = os.environ.get('PAGATH_GATEWAY') or (available[0] if available else None)
    if gateway not in available:
        raise SystemExit('La pasarela no está disponible para esta aplicación.')
    order = {
        'gateway': gateway,
        'reference': os.environ['PAGATH_REFERENCE'],
        # Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
        'amount': 1.00,
    }
    # El teléfono solo se envía si la pasarela elegida lo declara en su gatewayData (EnZona no lo declara).
    declares_phone = any(c['name'] == 'phone' for c in by_name[gateway].get('gatewayData', []))
    if declares_phone:
        order['gatewayData'] = {'phone': os.environ['PAGATH_PHONE']}
    # currencies lists the currencies the application can charge in with this gateway.
    # With several, choose one in PAGATH_CURRENCY; with one, Pagath uses it and it can be omitted.
    print('Monedas de', gateway + ':', ', '.join(by_name[gateway]['currencies']))
    if os.environ.get('PAGATH_CURRENCY'):
        order['currency'] = os.environ['PAGATH_CURRENCY']
    created = send_request(
        api + '/v1/payments/order', 'POST', json.dumps(order).encode(),
        {**headers, 'Content-Type': 'application/json'},
    )
    print('Orden creada o registrada:', json.dumps(created, ensure_ascii=False))
    order_id = urllib.parse.quote(created['id'], safe='')
    current = send_request(api + '/v1/payments/order/' + order_id, headers=headers)
    print('Estado conocido:', json.dumps(current, ensure_ascii=False))


if __name__ == '__main__':
    main()
