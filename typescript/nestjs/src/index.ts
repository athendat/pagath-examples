import 'reflect-metadata';
import { Controller, HttpCode, HttpException, Module, Post, Req, type RawBodyRequest } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { Request } from 'express';
import { PagathWebhookVerifier, type PagathWebhookEvent } from '@athendat/pagath-sdk';
import { crearCliente, ejecutarRecorrido } from './recorrido.js';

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

@Controller('webhooks')
class WebhooksController {
  @Post('pagath')
  @HttpCode(204)
  async recibir(@Req() req: RawBodyRequest<Request>): Promise<void> {
    let event: PagathWebhookEvent;
    try {
      // rawBody conserva el cuerpo en crudo: reserializar el JSON rompería la firma.
      if (!req.rawBody) throw new Error('Falta el cuerpo en crudo');
      event = verifier.verify(req.rawBody, req.headers);
    } catch { throw new HttpException('Webhook no válido', 400); }
    try { await procesarUnaVez(event); }
    catch { throw new HttpException('Falló el procesamiento del webhook', 500); }
  }
}

@Module({ controllers: [WebhooksController] })
class AppModule {}

const app = await NestFactory.create(AppModule, { rawBody: true });
const puerto = Number(process.env.PORT ?? '8080');
await app.listen(puerto, '127.0.0.1');
console.log(`Receptor: http://127.0.0.1:${puerto}/webhooks/pagath`);

try {
  await ejecutarRecorrido(crearCliente());
} catch (error) {
  await app.close();
  throw error;
}
