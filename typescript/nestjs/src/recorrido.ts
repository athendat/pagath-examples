import { PagathClient } from '@athendat/pagath-sdk';

function required(name: string): string {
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

  // El teléfono solo se envía si la pasarela elegida lo declara en su gatewayData (EnZona no lo declara).
  const declaresPhone = selected.gatewayData.some(field => field.name === 'phone');
  const created = await client.orders.create({
    gateway: selected.gateway,
    reference: required('PAGATH_REFERENCE'),
    amount: 1.0, // Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
    ...(currency ? { currency } : {}),
    ...(declaresPhone ? { gatewayData: { phone: required('PAGATH_PHONE') } } : {}),
  });
  console.log(`Creación: ${created.outcome}; id: ${created.resource.id}`);
  if (created.resource.link) console.log(`URL de la pasarela: ${created.resource.link}`);
  if (created.resource.qrCode) console.log(`QR de pago: ${created.resource.qrCode}`);
  const current = await client.orders.get(created.resource.id);
  console.log(`Orden ${current.resource.id}: creación ${current.resource.creationStatus}, pago ${current.resource.paymentStatus}`);
}
