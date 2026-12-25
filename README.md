# Ejemplos de integración con Pagath

Ejemplos ejecutables del recorrido de sandbox: obtener un token, consultar las pasarelas disponibles, crear una orden por 1.00 y recibir webhooks con firma verificada. La documentación completa está en el portal: <https://docs.pagath.cu>. Empieza por [Primeros pasos](https://docs.pagath.cu/primeros-pasos/).

| Carpeta | Contenido |
| --- | --- |
| `http/` | Recorrido HTTP (`recorrido.py`) y receptor de webhooks (`receptor.py`) con Python 3, sin dependencias. |
| `dotnet/sin-di/` | .NET con `PagathClient` y `PagathWebhookVerifier` construidos a mano, más receptor de webhooks. |
| `dotnet/con-di/` | .NET con `AddPagath` y `AddPagathWebhooks`, más receptor de webhooks. |
| `dotnet/retorno/` | .NET con Minimal API: crea una orden, recibe al pagador cuando vuelve y la completa o la cancela. |
| `typescript/express/` | TypeScript con Express y `PagathWebhookVerifier`: recorrido de sandbox, receptor de webhooks y retorno del pagador (`src/retorno.ts`). |
| `typescript/nestjs/` | TypeScript con NestJS y `PagathWebhookVerifier`: recorrido de sandbox y receptor de webhooks. |
| `python/` | Python con `pagath-sdk` y la biblioteca estándar: recorrido de sandbox (`recorrido.py`) y receptor de webhooks (`receptor.py`). Con Flask, el retorno del pagador (`retorno.py`). |
| `go/` | Go con `net/http` y `WebhookVerifier`: recorrido de sandbox (`cmd/recorrido`), receptor de webhooks (`cmd/receptor`) y retorno del pagador (`cmd/retorno`). |

## Requisitos

- Credenciales de sandbox y secreto de firma `whsec_`, que entrega el Administrador de Pagath (ver Primeros pasos).
- Python 3 para `http/`; Python 3.11 o superior para `python/`; .NET SDK 10 para `dotnet/`; Node 22 o superior para `typescript/`; Go 1.26 o superior para `go/`.
- Una URL HTTPS pública que enrute al receptor local, configurada como destino del webhook de tu aplicación.
- Los ejemplos .NET usan el paquete `Pagath.Sdk` `1.4.0` de NuGet.
- Los ejemplos TypeScript usan el paquete `@athendat/pagath-sdk` `1.4.0` de npm.
- El ejemplo Python usa el paquete `pagath-sdk` `1.0.0` de PyPI.
- El ejemplo Go usa el módulo `github.com/athendat/pagath-sdk-go` `v1.1.0`.

## Variables de entorno

| Variable | Uso |
| --- | --- |
| `PAGATH_CLIENT_ID`, `PAGATH_CLIENT_SECRET` | Credenciales de la aplicación conectada. |
| `PAGATH_WEBHOOK_SECRET` | Secreto de firma `whsec_...` de los webhooks. |
| `PAGATH_REFERENCE` | Referencia única de la orden (hasta 20 caracteres); cámbiala en cada ejecución. |
| `PAGATH_PHONE` | Teléfono de prueba. Solo se envía y solo se exige si la pasarela elegida lo declara en su `gatewayData` (Transfermóvil sí; EnZona no). |
| `PAGATH_GATEWAY` | Opcional. Pasarela de `GET /v1/payments/gateways`; por defecto, la primera disponible. |
| `PAGATH_CURRENCY` | Opcional. Moneda de la orden, una de las `currencies` de la pasarela elegida. Hace falta si tu aplicación cobra en varias monedas con esa pasarela; con una sola, omítela. |
| `PAGATH_RETURN_URL` | Opcional. Dirección a la que vuelve el pagador (`returnUrl`); solo se envía si la defines. Solo la admiten las pasarelas cuyo `capabilities.payerReturns` no es `none`, o las aplicaciones que usan la página de pago; en otro caso (como Transfermóvil en el flujo directo) Pagath responde `422 operation_not_supported`. EnZona la exige en el flujo directo, salvo que tu aplicación tenga un retorno configurado. |

Nunca guardes credenciales ni secretos en el código ni en el repositorio.

## Qué presentar al pagador

Presenta `paymentPageUrl` y, si no viene, `link`; o el `qrCode`. Una orden `created` puede llegar sin ninguno de los tres: consulta la orden otra vez al cabo de un momento y no crees otro cobro.

`paymentPageUrl` lleva un token secreto de la orden: es solo para ese pagador y no debe quedar en logs persistentes. Los ejemplos la muestran en la consola.

Un `201` no significa que la orden esté pagada: solo `paymentStatus` = `paid` confirma el cobro. Con un `202` (creación en curso o incierta), un `5xx`, un tiempo agotado o un corte al crear, no cambies `PAGATH_REFERENCE`: consulta la orden, o repite con la misma referencia y los mismos datos. Ver [Recuperar una operación incierta](https://docs.pagath.cu/guias/recuperar-operacion-incierta/).

## Ejecutar

```bash
# HTTP (receptor en una terminal, recorrido en otra)
python3 http/receptor.py
python3 http/recorrido.py

# .NET (el receptor escucha en ASPNETCORE_URLS)
export ASPNETCORE_URLS='http://127.0.0.1:8080'
dotnet run --project dotnet/sin-di   # o dotnet/con-di

# TypeScript (el receptor escucha en PORT, 8080 por defecto)
cd typescript/express   # o typescript/nestjs
npm install
npm run build
npm start

# Python (el receptor escucha en PORT, 8080 por defecto)
cd python
python3 -m venv .venv                                              # con pip
.venv/bin/python -m pip install --require-hashes -r requirements.txt
# o, con uv: uv venv && uv pip install -r requirements.txt
.venv/bin/python receptor.py    # receptor en una terminal
.venv/bin/python recorrido.py   # recorrido en otra

# Go (el receptor escucha en PORT, 8080 por defecto)
cd go
go run ./cmd/receptor    # receptor en una terminal
go run ./cmd/recorrido   # recorrido en otra
```

Atención: el sandbox de Transfermóvil cobra de verdad, por eso los ejemplos usan el importe mínimo, 1.00.

## Retorno del pagador

Los ejemplos de retorno recorren un pago con una pasarela que redirige, como EnZona: crean una orden de 10.00, muestran el enlace de pago y esperan al pagador en `http://localhost:8080/pedidos/volver`. Cuando vuelve, completan la orden (`payerReturn=return`) o la cancelan (`payerReturn=cancel`) y redirigen a la página del pedido, que es de tu tienda y aquí responde `404`. La explicación está en [Completar un pago](https://docs.pagath.cu/guias/completar-pago/).

Usan `enzona-emulada`, que no mueve dinero: dala de alta en tu aplicación ([Pasarelas emuladas](https://docs.pagath.cu/pasarelas/emuladas/)). Necesitan `PAGATH_CLIENT_ID`, `PAGATH_CLIENT_SECRET` y `PAGATH_REFERENCE`; con `PORT` cambias el puerto.

```bash
dotnet run --project dotnet/retorno                                        # .NET
(cd typescript/express && npm install && npm run build && npm run start:retorno)   # TypeScript
(cd go && go run ./cmd/retorno)                                            # Go
(cd python && .venv/bin/python retorno.py)                                 # Python, con el entorno ya instalado
```

Comprueba en la salida la línea `Completar <referencia>: paid`. La emulada confirma y completa a la vez cuando apruebas, así que ver la orden pagada no demuestra que tu código la complete.

## Licencia

[MIT](LICENSE)
