"""Recorrido de sandbox desde un servidor con Python 3."""
import base64
import json
import os
import sys
import urllib.parse
import urllib.request


def solicitar(url, method='GET', body=None, headers=None):
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def obtener_token(scopes):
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
    token_response = solicitar(token_url, 'POST', form, {
        'Authorization': auth,
        'Content-Type': 'application/x-www-form-urlencoded',
    })
    return token_response['access_token']


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] != 'token' or len(sys.argv) != 3:
            raise SystemExit('Uso: recorrido.py [token "permisos separados por espacios"]')
        print(obtener_token(sys.argv[2]))
        return
    api = os.environ.get('PAGATH_API_URL', 'https://sandbox.pagath.cu').rstrip('/')
    headers = {'Authorization': 'Bearer ' + obtener_token('payments:read payments:write')}
    gateways = solicitar(api + '/v1/payments/gateways', headers=headers)
    print('Pasarelas disponibles:', json.dumps(gateways, ensure_ascii=False))
    por_nombre = {g['gateway']: g for g in gateways['gateways']}
    disponibles = list(por_nombre)
    gateway = os.environ.get('PAGATH_GATEWAY') or (disponibles[0] if disponibles else None)
    if gateway not in disponibles:
        raise SystemExit('La pasarela no está disponible para esta aplicación.')
    order = {
        'gateway': gateway,
        'reference': os.environ['PAGATH_REFERENCE'],
        # Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
        'amount': 1.00,
    }
    # El teléfono solo se envía si la pasarela elegida lo declara en su gatewayData (EnZona no lo declara).
    declara_telefono = any(c['name'] == 'phone' for c in por_nombre[gateway].get('gatewayData', []))
    if declara_telefono:
        order['gatewayData'] = {'phone': os.environ['PAGATH_PHONE']}
    if os.environ.get('PAGATH_WEBHOOK_TARGET'):
        order['webhookTarget'] = os.environ['PAGATH_WEBHOOK_TARGET']
    created = solicitar(
        api + '/v1/payments/order', 'POST', json.dumps(order).encode(),
        {**headers, 'Content-Type': 'application/json'},
    )
    print('Orden creada o registrada:', json.dumps(created, ensure_ascii=False))
    order_id = urllib.parse.quote(created['id'], safe='')
    current = solicitar(api + '/v1/payments/order/' + order_id, headers=headers)
    print('Estado conocido:', json.dumps(current, ensure_ascii=False))


if __name__ == '__main__':
    main()
