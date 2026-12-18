import { Router } from 'express';
import { canEdit } from '../middleware/requireRole.js';
import { createMaintenance, findMaintenance, updateMaintenance } from '../services/maintenance.js';
import { maintenanceQuerySchema, maintenanceSchema, parseId } from '../validation/schemas.js';

export function maintenanceRoutes(ctx) {
  const { db, config } = ctx;
  const router = Router();

  router.get('/maintenance', async (req, res) => {
    res.json(await findMaintenance(ctx, maintenanceQuerySchema.parse(req.query)));
  });
  router.post('/assets/:id/maintenance', canEdit, async (req, res) => {
    const assetId = parseId(req.params.id);
    const input = maintenanceSchema.parse(req.body);
    await db.tx(req.user, (tx) => createMaintenance(tx, config, assetId, input));
    res.status(201).json({ ok: true });
  });
  router.put('/maintenance/:id', canEdit, async (req, res) => {
    const id = parseId(req.params.id);
    const input = maintenanceSchema.parse(req.body);
    await db.tx(req.user, (tx) => updateMaintenance(tx, config, id, input));
    res.json({ ok: true });
  });

  return router;
}
