import { app } from './server.js';
import { createClient, runWalkthrough } from './recorrido.js';

const port = Number(process.env.PORT ?? '8080');
const server = app.listen(port, '127.0.0.1', () => {
  console.log(`Receptor: http://127.0.0.1:${port}/webhooks/pagath`);
});

try {
  await runWalkthrough(createClient());
} catch (error) {
  server.close();
  throw error;
}
