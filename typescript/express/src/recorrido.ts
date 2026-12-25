import { PagathClient } from '@athendat/pagath-sdk';

export function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Falta ${name}`);
  return value;
}

export function createClient(): PagathClient {
  return new PagathClient({
    environment: 'sandbox',
    clientId: required('PAGATH_CLIENT_ID'),
    clientSecret: required('PAGATH_CLIENT_SECRET'),
    scopes: ['payments:read', 'payments:write'],
  });
}

export async function runWalkthrough(client: PagathClient): Promise<void> {
  const gateways = await client.gateways.list();
  const name = process.env.PAGATH_GATEWAY ?? gateways[0]?.gateway;
  const selected = gateways.find(item => item.gateway === name);
  if (!selected) throw new Error('La pasarela no está disponible para esta aplicación.');

  // currencies lists the currencies the application can charge in with this gateway.
  // With several, choose one in PAGATH_CURRENCY; with one, Pagath uses it and it can be omitted.
  console.log(`Monedas de ${selected.gateway}: ${selected.currencies.join(', ')}`);
  const currency = process.env.PAGATH_CURRENCY;

  // Optional, and only for gateways that send the payer back or for the payment page.
  const returnUrl = process.env.PAGATH_RETURN_URL;

  // El teléfono solo se envía si la pasarela elegida lo declara en su gatewayData (EnZona no lo declara).
  const declaresPhone = selected.gatewayData.some(field => field.name === 'phone');
  const created = await client.orders.create({
    gateway: selected.gateway,
    reference: required('PAGATH_REFERENCE'),
    amount: 1.0, // Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
    ...(currency ? { currency } : {}),
    ...(returnUrl ? { returnUrl } : {}),
    ...(declaresPhone ? { gatewayData: { phone: required('PAGATH_PHONE') } } : {}),
  });
  console.log(`Creación: ${created.outcome}; id: ${created.resource.id}`);
  const current = await client.orders.get(created.resource.id);
  const order = current.resource;
  console.log(`Orden ${order.id}: creación ${order.creationStatus}, pago ${order.paymentStatus}`);

  // What to present to the payer: paymentPageUrl or else link, and/or the qrCode.
  const payUrl = order.paymentPageUrl ?? order.link;
  if (order.creationStatus === 'rejected') {
    console.log('La orden fue rechazada: no hay nada que presentar al pagador.');
  } else if (order.paymentStatus && order.paymentStatus !== 'pending') {
    console.log(`Estado del pago: ${order.paymentStatus}. No hay nada que presentar al pagador.`);
  } else if (!payUrl && !order.qrCode) {
    console.log('Todavía no hay instrucciones de pago: consulta la orden otra vez al cabo de un momento. No crees otro cobro.');
  } else {
    // paymentPageUrl carries a secret token of the order: only for this payer, never in persistent logs.
    if (payUrl) console.log(`Presenta al pagador esta URL: ${payUrl}`);
    if (order.qrCode) console.log(`Presenta al pagador este código QR: ${order.qrCode}`);
  }
}
