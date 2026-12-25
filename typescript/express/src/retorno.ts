// Recorrido con una pasarela que redirige: crea la orden, recibe al pagador cuando vuelve y la completa o la cancela.
// Guía: https://docs.pagath.cu/guias/completar-pago/
import express from 'express';
import { PagathError } from '@athendat/pagath-sdk';
import { createClient, required } from './recorrido.js';

const client = createClient();
const port = Number(process.env.PORT ?? '8080');

const created = await client.orders.create({
  gateway: 'enzona-emulada', // En producción, 'enzona'.
  reference: required('PAGATH_REFERENCE'),
  amount: 10, // Terminado en .00, la pasarela emulada espera al pagador.
  returnUrl: `http://localhost:${port}/pedidos/volver`,
});
const order = created.resource;

// De qué pedido es cada orden de Pagath. En producción es tu base de datos,
// y ahí compruebas también que el pedido es del cliente de la sesión.
const purchases = new Map([[order.id, order.reference]]);

const app = express();

app.get('/pedidos/volver', async (req, res) => {
  const orderId = String(req.query.orderId);
  const reference = purchases.get(orderId);
  if (!reference) {
    res.sendStatus(404);
    return;
  }

  try {
    if (req.query.payerReturn === 'return') {
      const completed = await client.orders.complete(orderId);
      // Entrega solo si es `paid`, y una sola vez: el webhook también te avisará.
      console.log(`Completar ${reference}: ${completed.resource.paymentStatus}`);
    } else if (req.query.payerReturn === 'cancel') {
      const canceled = await client.orders.cancel(orderId);
      console.log(`Cancelar ${reference}: ${canceled.resource.paymentStatus}`);
    }
  } catch (error) {
    if (!(error instanceof PagathError)) throw error;
    // El pedido sigue pendiente: lo resolverá tu repaso periódico.
    console.error(`Pagath no confirmó la operación de ${reference}:`, error.message);
  }

  res.redirect(`/pedidos/${reference}`);
});

app.listen(port, 'localhost', () => {
  console.log(`Orden ${order.id}. Abre esta dirección para pagar: ${order.paymentPageUrl ?? order.link}`);
});
