import { randomUUID } from 'node:crypto';
import { insertRow } from '../lib/db.js';
import { AppError, notFound } from '../lib/errors.js';
import { getAsset } from './assets.js';

const CATEGORIES = ['invoice', 'warranty', 'photo', 'other'];

// The file's first bytes decide its type. The name and the browser's claim can be wrong.
const SIGNATURES = [
  { mime: 'application/pdf', extension: 'pdf', bytes: [0x25, 0x50, 0x44, 0x46, 0x2d] },
  { mime: 'image/jpeg', extension: 'jpg', bytes: [0xff, 0xd8, 0xff] },
  { mime: 'image/png', extension: 'png', bytes: [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a] },
];

export async function addAttachment({ db, storage }, user, assetId, file, category) {
  if (!file) throw new AppError(400, 'Choose a file to upload.');
  const type = SIGNATURES.find((s) => s.bytes.every((byte, i) => file.buffer[i] === byte));
  if (!type) throw new AppError(400, 'Only PDF, JPG and PNG files can be uploaded.');
  await getAsset(db, assetId);

  const path = `${assetId}/${randomUUID()}.${type.extension}`;
  await storage.upload(path, file.buffer, type.mime);
  try {
    return await db.tx(user, (tx) => insertRow(tx, 'attachments', {
      asset_id: assetId,
      category: CATEGORIES.includes(category) ? category : 'other',
      // Browsers send the name as UTF-8, which the upload library reads as Latin-1.
      file_name: Buffer.from(file.originalname, 'latin1').toString('utf8').slice(0, 200),
      mime_type: type.mime,
      size_bytes: file.size,
      storage_path: path,
      uploaded_by: user.full_name,
    }));
  } catch (error) {
    await storage.remove(path).catch(() => {});
    throw error;
  }
}

export async function attachmentUrl({ db, storage }, id) {
  const { rows } = await db.query('select storage_path, file_name from attachments where id = $1', [id]);
  if (!rows[0]) throw notFound('File');
  return storage.signedUrl(rows[0].storage_path, rows[0].file_name);
}
