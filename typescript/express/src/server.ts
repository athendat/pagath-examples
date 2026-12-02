import express from 'express';
import { PagathWebhookVerifier, type PagathWebhookEvent } from '@athendat/pagath-sdk';

const secret = process.env.PAGATH_WEBHOOK_SECRET;
if (!secret) throw new Error('Falta PAGATH_WEBHOOK_SECRET');
const verifier = new PagathWebhookVerifier(secret);

// Demostración para un solo proceso. En producción, guarda el eventId y el cambio de negocio en la misma transacción.
const completed = new Set<string>();
const inFlight = new Map<string, Promise<void>>();

async function handle(event: PagathWebhookEvent): Promise<void> {
  console.log(`Webhook verificado ${event.eventId}: ${event.eventType}`);
  if (event.known && event.eventType.startsWith('payment.')) {
    console.log(`Orden ${event.data.orderId}: ${event.data.paymentStatus}`);
  }
}

// Un reintento llega con el mismo eventId: se confirma sin repetir el efecto.
async function handleOnce(event: PagathWebhookEvent): Promise<void> {
  if (completed.has(event.eventId)) return;
  let work = inFlight.get(event.eventId);
  if (!work) {
    work = handle(event).then(() => { completed.add(event.eventId); });
    inFlight.set(event.eventId, work);
  }
  try { await work; } finally { if (inFlight.get(event.eventId) === work) inFlight.delete(event.eventId); }
}

export const app = express();

// express.raw entrega el cuerpo en crudo: reserializar el JSON rompería la firma.
app.post('/webhooks/pagath', express.raw({ type: 'application/json' }), async (req, res) => {
  let event: PagathWebhookEvent;
  try { event = verifier.verify(req.body, req.headers); }
  catch { res.sendStatus(400); return; }
  try { await handleOnce(event); res.sendStatus(204); }
  catch { res.sendStatus(500); }
});
