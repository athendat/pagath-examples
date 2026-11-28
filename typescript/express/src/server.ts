import express from 'express';
import { PagathWebhookVerifier, type PagathWebhookEvent } from '@athendat/pagath-sdk';

const secreto = process.env.PAGATH_WEBHOOK_SECRET;
if (!secreto) throw new Error('Falta PAGATH_WEBHOOK_SECRET');
const verifier = new PagathWebhookVerifier(secreto);

// Demostración para un solo proceso. En producción, guarda el eventId y el cambio de negocio en la misma transacción.
const completados = new Set<string>();
const enCurso = new Map<string, Promise<void>>();

async function procesar(event: PagathWebhookEvent): Promise<void> {
  console.log(`Webhook verificado ${event.eventId}: ${event.eventType}`);
  if (event.known && event.eventType.startsWith('payment.')) {
    console.log(`Orden ${event.data.orderId}: ${event.data.paymentStatus}`);
  }
}

// Un reintento llega con el mismo eventId: se confirma sin repetir el efecto.
async function procesarUnaVez(event: PagathWebhookEvent): Promise<void> {
  if (completados.has(event.eventId)) return;
  let trabajo = enCurso.get(event.eventId);
  if (!trabajo) {
    trabajo = procesar(event).then(() => { completados.add(event.eventId); });
    enCurso.set(event.eventId, trabajo);
  }
  try { await trabajo; } finally { if (enCurso.get(event.eventId) === trabajo) enCurso.delete(event.eventId); }
}

export const app = express();

// express.raw entrega el cuerpo en crudo: reserializar el JSON rompería la firma.
app.post('/webhooks/pagath', express.raw({ type: 'application/json' }), async (req, res) => {
  let event: PagathWebhookEvent;
  try { event = verifier.verify(req.body, req.headers); }
  catch { res.sendStatus(400); return; }
  try { await procesarUnaVez(event); res.sendStatus(204); }
  catch { res.sendStatus(500); }
});
