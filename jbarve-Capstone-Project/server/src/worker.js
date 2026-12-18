// Start-up file for Cloudflare Workers. On a normal computer or server, index.js is used instead.
// Cloudflare serves the web pages itself, so only /api requests arrive here.
import { handleAsNodeRequest } from 'cloudflare:node';
import { createApp } from './app.js';
import { loadConfig } from './config.js';
import { createDb } from './lib/db.js';
import { createAuth, createStorage } from './lib/supabase.js';

const PORT = 8080; // Only a label inside the Worker. Nothing is opened to the internet.
let started = false;

function start(request, env) {
  const config = loadConfig({
    ...env,
    DATABASE_URL: env.HYPERDRIVE?.connectionString,
    APP_URL: env.APP_URL || new URL(request.url).origin,
    NODE_ENV: 'production',
  });
  config.hyperdrive = true;
  createApp({
    config,
    db: createDb(config),
    auth: createAuth(config),
    storage: createStorage(config),
    rateLimiter: async (req, res, next) => {
      const { success } = await env.RATE_LIMITER.limit({ key: req.get('cf-connecting-ip') ?? 'unknown' });
      if (success) next();
      else res.status(429).json({ error: 'Too many requests. Please wait a minute and try again.' });
    },
  }).listen(PORT);
  started = true;
}

export default {
  async fetch(request, env) {
    try {
      if (!started) start(request, env);
    } catch (error) {
      console.error(error.message); // Shown in the Worker's logs on Cloudflare.
      return Response.json({ error: 'The server is not set up correctly. Check its settings.' }, { status: 500 });
    }
    return handleAsNodeRequest(PORT, request);
  },
};
