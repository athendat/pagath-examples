import { app } from './server.js';
import { crearCliente, ejecutarRecorrido } from './recorrido.js';

const puerto = Number(process.env.PORT ?? '8080');
const server = app.listen(puerto, '127.0.0.1', () => {
  console.log(`Receptor: http://127.0.0.1:${puerto}/webhooks/pagath`);
});

try {
  await ejecutarRecorrido(crearCliente());
} catch (error) {
  server.close();
  throw error;
}
