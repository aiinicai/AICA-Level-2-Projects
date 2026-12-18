import { Router } from 'express';
import { getDashboard } from '../services/dashboard.js';

export function dashboardRoutes(ctx) {
  const router = Router();
  router.get('/dashboard', async (req, res) => res.json(await getDashboard(ctx)));
  return router;
}
