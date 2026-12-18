import { Router } from 'express';
import { adminOnly } from '../middleware/requireRole.js';
import { findAudit } from '../services/audit.js';
import { inviteUser, listUsers, resetLink, updateUser } from '../services/users.js';
import { auditQuerySchema, inviteSchema, userUpdateSchema } from '../validation/schemas.js';

export function userRoutes(ctx) {
  const router = Router();
  router.get('/users', adminOnly, async (req, res) => res.json(await listUsers(ctx)));
  router.post('/users', adminOnly, async (req, res) => {
    res.status(201).json({ link: await inviteUser(ctx, req.user, inviteSchema.parse(req.body)) });
  });
  router.put('/users/:id', adminOnly, async (req, res) => {
    await updateUser(ctx, req.user, req.params.id, userUpdateSchema.parse(req.body));
    res.json({ ok: true });
  });
  router.post('/users/:id/reset-link', adminOnly, async (req, res) => {
    res.json({ link: await resetLink(ctx, req.params.id) });
  });
  router.get('/audit-log', adminOnly, async (req, res) => {
    res.json(await findAudit(ctx, auditQuerySchema.parse(req.query)));
  });
  return router;
}
