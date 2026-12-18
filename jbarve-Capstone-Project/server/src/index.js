import { fileURLToPath } from 'node:url';
import { createApp } from './app.js';
import { loadConfig } from './config.js';
import { createDb } from './lib/db.js';
import { createAuth, createStorage } from './lib/supabase.js';

const config = loadConfig();
const app = createApp({
  config,
  db: createDb(config),
  auth: createAuth(config),
  storage: createStorage(config),
  clientDir: fileURLToPath(new URL('../../client/dist', import.meta.url)),
});

app.listen(config.port, () => console.log(`IT Asset Inventory server is running on port ${config.port}`));
