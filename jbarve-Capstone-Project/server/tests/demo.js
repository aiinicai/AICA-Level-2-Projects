// Local demo: sample data in memory and no passwords. Everything is lost when it stops.
// It only accepts connections from this computer and must never be used for hosting.
import express from 'express';
import { createTestApp } from './support.js';

const { app, files } = await createTestApp({ demo: true });
const port = Number(process.env.PORT) || 3001;

const demo = express();
demo.get('/demo-files/*path', (req, res) => {
  const file = files.get(req.params.path.join('/'));
  if (!file) return res.sendStatus(404);
  res.type(file.type).send(file.buffer);
});
demo.use(app);
demo.listen(port, '127.0.0.1', () => console.log(`Demo running at http://127.0.0.1:${port} (press Ctrl+C to stop)`));
