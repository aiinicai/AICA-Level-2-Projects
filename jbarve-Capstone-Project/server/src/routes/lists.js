import { Router } from 'express';
import { adminOnly, canEdit } from '../middleware/requireRole.js';
import { createItem, LISTS, readList, updateItem } from '../services/lists.js';
import { listSchemas, parseId } from '../validation/schemas.js';

/** Creates the same three addresses for asset types, locations, vendors and people. */
export function listRoutes({ db }) {
  const router = Router();
  for (const [name, list] of Object.entries(LISTS)) {
    const role = list.adminOnly ? adminOnly : canEdit;
    router.get(`/${name}`, async (req, res) => res.json(await readList(db, list)));
    router.post(`/${name}`, role, async (req, res) => {
      const input = listSchemas[name].parse(req.body);
      const row = await db.tx(req.user, (tx) => createItem(tx, list, input));
      res.status(201).json({ id: row.id });
    });
    router.put(`/${name}/:id`, role, async (req, res) => {
      const id = parseId(req.params.id);
      const input = listSchemas[name].parse(req.body);
      await db.tx(req.user, (tx) => updateItem(tx, list, id, input));
      res.json({ ok: true });
    });
  }
  return router;
}
