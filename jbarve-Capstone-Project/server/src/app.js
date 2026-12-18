import { existsSync } from 'node:fs';
import express from 'express';
import { rateLimit } from 'express-rate-limit';
import helmet from 'helmet';
import { notFound } from './lib/errors.js';
import { authenticate } from './middleware/auth.js';
import { errorHandler } from './middleware/errorHandler.js';
import { assetRoutes } from './routes/assets.js';
import { dashboardRoutes } from './routes/dashboard.js';
import { listRoutes } from './routes/lists.js';
import { maintenanceRoutes } from './routes/maintenance.js';
import { userRoutes } from './routes/users.js';

/**
 * ctx = { config, db, auth, storage }. Tests pass their own versions of these.
 * Optional: clientDir (folder of built web pages to serve) and rateLimiter (replaces the built-in one).
 */
export function createApp(ctx) {
  const { config } = ctx;
  const app = express();
  app.set('trust proxy', 1);
  app.use(helmet({
    contentSecurityPolicy: {
      directives: {
        connectSrc: ["'self'", config.supabaseUrl].filter(Boolean),
        upgradeInsecureRequests: config.production ? [] : null,
      },
    },
  }));

  app.get('/api/health', (req, res) => res.json({ ok: true }));
  app.use('/api', ctx.rateLimiter ?? rateLimit({
    windowMs: 60_000,
    limit: 300,
    standardHeaders: true,
    legacyHeaders: false,
    message: { error: 'Too many requests. Please wait a minute and try again.' },
  }));

  // Public settings the login page needs. The secret key is never included.
  app.get('/api/config', (req, res) => res.json({
    supabaseUrl: config.supabaseUrl,
    supabasePublishableKey: config.supabasePublishableKey,
    currency: config.currency,
    locale: config.locale,
    timezone: config.timezone,
    demo: config.demo === true,
  }));

  app.use('/api', authenticate(ctx));
  app.use('/api/assets/import', express.json({ limit: '5mb' }));
  app.use('/api', express.json({ limit: '200kb' }));

  app.get('/api/me', (req, res) => res.json(req.user));
  app.use('/api', dashboardRoutes(ctx));
  app.use('/api', assetRoutes(ctx));
  app.use('/api', maintenanceRoutes(ctx));
  app.use('/api', listRoutes(ctx));
  app.use('/api', userRoutes(ctx));
  app.use('/api', () => { throw notFound('Address'); });

  if (ctx.clientDir && existsSync(ctx.clientDir)) {
    app.use(express.static(ctx.clientDir));
    app.get('/{*path}', (req, res) => res.sendFile('index.html', { root: ctx.clientDir }));
  }

  app.use(errorHandler);
  return app;
}
