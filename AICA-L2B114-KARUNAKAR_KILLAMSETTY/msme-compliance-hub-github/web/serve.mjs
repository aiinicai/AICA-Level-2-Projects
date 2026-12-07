// Serves the built app (web/dist) on http://localhost:5173 with no npm packages.
// Usage:  node serve.mjs            (from the web folder)
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(fileURLToPath(new URL('.', import.meta.url)), 'dist');
const port = Number(process.env.PORT || 5173);
const types = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml',
  '.json': 'application/json', '.png': 'image/png', '.ico': 'image/x-icon', '.woff2': 'font/woff2', '.map': 'application/json',
};

createServer(async (req, res) => {
  try {
    const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname)).replace(/^([/\\])+/, '');
    let file = join(root, path);
    if (!file.startsWith(root)) { res.writeHead(403).end(); return; }
    let ok = false;
    try { ok = (await stat(file)).isFile(); } catch { /* not found */ }
    if (!ok && path.startsWith('assets')) { res.writeHead(404, { 'Content-Type': 'text/plain' }).end('Not found - reload the page'); return; }
    if (!ok) file = join(root, 'index.html');            // single-page app: unknown routes -> index.html
    const body = await readFile(file);
    res.writeHead(200, {
      'Content-Type': types[extname(file)] || 'application/octet-stream',
      'Cache-Control': file.includes(join('dist', 'assets')) ? 'public, max-age=31536000, immutable' : 'no-store',
    });
    res.end(body);
  } catch (e) {
    res.writeHead(500).end(String(e));
  }
}).listen(port, () => console.log(`MSME Compliance Hub running at http://localhost:${port}  (Ctrl+C to stop)`));
