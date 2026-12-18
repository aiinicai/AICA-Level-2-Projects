import { Router } from 'express';
import multer from 'multer';
import { z } from 'zod';
import { today } from '../config.js';
import { toCsv } from '../lib/toCsv.js';
import { adminOnly, canEdit } from '../middleware/requireRole.js';
import * as assets from '../services/assets.js';
import { addAttachment, attachmentUrl } from '../services/attachments.js';
import { importAssets, importTemplate } from '../services/importAssets.js';
import {
  assetCreateSchema, assetQuerySchema, assetUpdateSchema, issueSchema, moveSchema, parseId,
  purchaseSchema, retireSchema, returnSchema, transferSchema,
} from '../validation/schemas.js';

const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 10 * 1024 * 1024, files: 1 } });

const EXPORT_COLUMNS = [
  ['Asset number', (a) => a.asset_number], ['Type', (a) => a.type_name], ['Make', (a) => a.make],
  ['Model', (a) => a.model], ['Serial number', (a) => a.serial_number], ['Status', (a) => a.status.replace('_', ' ')],
  ['Condition', (a) => a.condition], ['Location', (a) => a.location_name], ['Custodian', (a) => a.custodian_name],
  ['Employee code', (a) => a.custodian_code], ['Department', (a) => a.department], ['Vendor', (a) => a.vendor_name],
  ['PO number', (a) => a.po_number], ['Invoice number', (a) => a.invoice_number], ['Purchase date', (a) => a.purchase_date],
  ['Cost', (a) => a.cost], ['Tax', (a) => a.tax], ['Total', (a) => a.total], ['Warranty start', (a) => a.warranty_start],
  ['Warranty end', (a) => a.warranty_end], ['Repair cost', (a) => a.repair_cost], ['Notes', (a) => a.notes],
  ['Extra details', (a) => a.type_fields.filter((f) => a.custom_values[f.key] !== undefined)
    .map((f) => `${f.label}: ${a.custom_values[f.key]}`).join('; ')],
];

function sendCsv(res, name, csv) {
  res.type('text/csv').attachment(name).send(csv);
}

export function assetRoutes(ctx) {
  const { db, config } = ctx;
  const router = Router();

  router.get('/assets', async (req, res) => res.json(await assets.findAssets(ctx, assetQuerySchema.parse(req.query))));
  router.get('/assets/export', async (req, res) => {
    const { rows } = await assets.findAssets(ctx, assetQuerySchema.parse(req.query), { all: true });
    sendCsv(res, `assets-${today(config)}.csv`, toCsv(EXPORT_COLUMNS, rows));
  });
  router.get('/assets/import/template', canEdit, async (req, res) => {
    sendCsv(res, 'asset-import-template.csv', await importTemplate(ctx));
  });
  router.post('/assets/import', canEdit, async (req, res) => {
    const { csv, commit } = z.object({ csv: z.string().min(1, 'Choose a file'), commit: z.boolean() }).parse(req.body);
    res.json(await importAssets(ctx, req.user, csv, commit));
  });

  router.get('/assets/:id', async (req, res) => res.json(await assets.getAssetDetail(ctx, parseId(req.params.id))));
  router.get('/assets/:id/history', async (req, res) => res.json(await assets.getAssetHistory(ctx, parseId(req.params.id))));

  router.post('/assets', canEdit, async (req, res) => {
    const input = assetCreateSchema.parse(req.body);
    const asset = await db.tx(req.user, (tx) => assets.createAsset(tx, config, input));
    res.status(201).json({ id: asset.id, asset_number: asset.asset_number });
  });

  // Every change below follows the same steps: check the form, save in one transaction, confirm.
  const change = (method, path, role, schema, save) => {
    router[method](`/assets/:id${path}`, role, async (req, res) => {
      const id = parseId(req.params.id);
      const input = schema?.parse(req.body);
      await db.tx(req.user, (tx) => save(tx, id, input));
      res.json({ ok: true });
    });
  };
  change('put', '', canEdit, assetUpdateSchema, (tx, id, input) => assets.updateAsset(tx, id, input));
  change('put', '/purchase', canEdit, purchaseSchema, (tx, id, input) => assets.savePurchase(tx, config, id, input));
  change('post', '/issue', canEdit, issueSchema, (tx, id, input) => assets.issueAsset(tx, config, id, input));
  change('post', '/return', canEdit, returnSchema, (tx, id, input) => assets.returnAsset(tx, config, id, input));
  change('post', '/transfer', canEdit, transferSchema, (tx, id, input) => assets.transferAsset(tx, config, id, input));
  change('post', '/move', canEdit, moveSchema, (tx, id, input) => assets.moveAsset(tx, config, id, input));
  change('post', '/retire', adminOnly, retireSchema, (tx, id, input) => assets.retireAsset(tx, config, id, input));
  change('post', '/restore', adminOnly, null, (tx, id) => assets.restoreAsset(tx, id));

  router.post('/assets/:id/attachments', canEdit, upload.single('file'), async (req, res) => {
    await addAttachment(ctx, req.user, parseId(req.params.id), req.file, req.body?.category);
    res.status(201).json({ ok: true });
  });
  router.get('/attachments/:id/url', async (req, res) => {
    res.json({ url: await attachmentUrl(ctx, parseId(req.params.id)) });
  });

  return router;
}
