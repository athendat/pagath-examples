# Ejemplo con el SDK de Python

Recorrido de sandbox y receptor de webhooks con el paquete [`pagath-sdk`](https://pypi.org/project/pagath-sdk/) `1.0.0` de PyPI. Requiere Python 3.11 o superior. Para el ejemplo sin dependencias, mira `http/`.

| Archivo | Contenido |
| --- | --- |
| `recorrido.py` | Lista las pasarelas, crea una orden por 1.00 y la consulta. |
| `receptor.py` | Receptor de webhooks con la biblioteca estándar; verifica la firma con `pagath.WebhookVerifier`. |
| `retorno.py` | Con Flask: crea una orden con `enzona-emulada`, recibe al pagador cuando vuelve y la completa o la cancela. |
| `comprobar.py` | Comprobación sin credenciales ni red: webhooks firmados y un Pagath simulado en memoria. |
| `requirements.in`, `requirements.txt` | `pagath-sdk==1.0.0`, `flask` (solo para `retorno.py`) y las dependencias resueltas, con sus hashes. |

## Instalar

Con pip:

```bash
cd python
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
```

Con uv:

```bash
cd python
uv venv
uv pip install -r requirements.txt
```

## Ejecutar contra el sandbox

Define `PAGATH_CLIENT_ID`, `PAGATH_CLIENT_SECRET` y `PAGATH_REFERENCE` (único en cada ejecución, hasta 20 caracteres). Si la pasarela elegida pide teléfono, define también `PAGATH_PHONE`. Las demás variables, en el README de la raíz.

```bash
.venv/bin/python recorrido.py
```

El receptor escucha en `PORT` (8080 por defecto), en `/webhooks/pagath`, y necesita `PAGATH_WEBHOOK_SECRET`:

```bash
.venv/bin/python receptor.py
```

El retorno del pagador escucha en `PORT` (8080 por defecto), en `/pedidos/volver`, y necesita las mismas credenciales y `PAGATH_REFERENCE`:

```bash
.venv/bin/python retorno.py
```

Si la creación de la orden termina con un resultado incierto, el recorrido consulta la orden por su referencia y no repite el envío. Un importe siempre es un `Decimal`, nunca un `float`.

## Comprobar sin credenciales

```bash
.venv/bin/python comprobar.py
```
