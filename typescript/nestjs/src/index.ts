import 'reflect-metadata';
import { Controller, HttpCode, HttpException, Module, Post, Req, type RawBodyRequest } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { Request } from 'express';
import { PagathWebhookVerifier, type PagathWebhookEvent } from '@athendat/pagath-sdk';
import { createClient, runWalkthrough } from './recorrido.js';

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

@Controller('webhooks')
class WebhooksController {
  @Post('pagath')
  @HttpCode(204)
  async receive(@Req() req: RawBodyRequest<Request>): Promise<void> {
    let event: PagathWebhookEvent;
    try {
      // rawBody conserva el cuerpo en crudo: reserializar el JSON rompería la firma.
      if (!req.rawBody) throw new Error('Falta el cuerpo en crudo');
      event = verifier.verify(req.rawBody, req.headers);
    } catch { throw new HttpException('Webhook no válido', 400); }
    try { await handleOnce(event); }
    catch { throw new HttpException('Falló el procesamiento del webhook', 500); }
  }
}

@Module({ controllers: [WebhooksController] })
class AppModule {}

const app = await NestFactory.create(AppModule, { rawBody: true });
const port = Number(process.env.PORT ?? '8080');
await app.listen(port, '127.0.0.1');
console.log(`Receptor: http://127.0.0.1:${port}/webhooks/pagath`);

try {
  await runWalkthrough(createClient());
} catch (error) {
  await app.close();
  throw error;
}
