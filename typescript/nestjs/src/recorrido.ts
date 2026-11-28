import { PagathClient } from '@athendat/pagath-sdk';

function requerida(nombre: string): string {
  const valor = process.env[nombre];
  if (!valor) throw new Error(`Falta ${nombre}`);
  return valor;
}

export function crearCliente(): PagathClient {
  return new PagathClient({
    environment: 'sandbox',
    clientId: requerida('PAGATH_CLIENT_ID'),
    clientSecret: requerida('PAGATH_CLIENT_SECRET'),
    scopes: ['payments:read', 'payments:write'],
  });
}

export async function ejecutarRecorrido(client: PagathClient): Promise<void> {
  const gateways = await client.gateways.list();
  const nombre = process.env.PAGATH_GATEWAY ?? gateways[0]?.gateway;
  const elegida = gateways.find(item => item.gateway === nombre);
  if (!elegida) throw new Error('La pasarela no está disponible para esta aplicación.');

  // El teléfono solo se envía si la pasarela elegida lo declara en su gatewayData (EnZona no lo declara).
  const declaraTelefono = elegida.gatewayData.some(campo => campo.name === 'phone');
  const creada = await client.orders.create({
    gateway: elegida.gateway,
    reference: requerida('PAGATH_REFERENCE'),
    amount: 1.0, // Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
    ...(process.env.PAGATH_WEBHOOK_TARGET ? { webhookTarget: process.env.PAGATH_WEBHOOK_TARGET } : {}),
    ...(declaraTelefono ? { gatewayData: { phone: requerida('PAGATH_PHONE') } } : {}),
  });
  console.log(`Creación: ${creada.outcome}; id: ${creada.resource.id}`);
  if (creada.resource.link) console.log(`URL de la pasarela: ${creada.resource.link}`);
  if (creada.resource.qrCode) console.log(`QR de pago: ${creada.resource.qrCode}`);
  const actual = await client.orders.get(creada.resource.id);
  console.log(`Orden ${actual.resource.id}: creación ${actual.resource.creationStatus}, pago ${actual.resource.paymentStatus}`);
}
