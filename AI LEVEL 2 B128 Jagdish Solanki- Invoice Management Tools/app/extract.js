/* Reading invoices: e-invoice QR code first, then PDF text, then OCR.
   Then the text is turned into invoice fields. All work happens in this browser. */
(function () {
  'use strict';
  const G = window.GST;
  const LIB = {
    pdfWorker: 'libs/pdfjs-3.11.174/pdf.worker.min.js',
    tessWorker: 'libs/tesseract-5.1.1/worker.min.js',
    tessCore: 'libs/tesseract-core-5.1.1',
    tessLang: 'libs/tesseract-lang-eng-4.0.0-best-int'
  };
  const abs = p => new URL(p, location.href).href;
  const IS_FILE = location.protocol === 'file:';

  if (window.pdfjsLib) pdfjsLib.GlobalWorkerOptions.workerSrc = LIB.pdfWorker;

  // ---------------------------------------------------------------- canvas helpers
  function makeCanvas(w, h) {
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
    return c;
  }
  async function renderPdfPage(page, scale) {
    const vp = page.getViewport({ scale });
    const c = makeCanvas(vp.width, vp.height);
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
    // 'print' mode draws without waiting for screen refreshes, so reading keeps going
    // even when the user switches to another tab or minimises the browser.
    await page.render({ canvasContext: ctx, viewport: vp, intent: 'print' }).promise;
    return c;
  }
  async function imageFileToCanvas(file, maxSide) {
    const bmp = await createImageBitmap(file);
    let s = 1;
    const big = Math.max(bmp.width, bmp.height);
    if (big > maxSide) s = maxSide / big;
    if (big < 1600) s = 1600 / big; // small photos: upscale for OCR
    const c = makeCanvas(bmp.width * s, bmp.height * s);
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(bmp, 0, 0, c.width, c.height);
    bmp.close && bmp.close();
    return c;
  }
  function cropCanvas(src, x, y, w, h, scale) {
    const c = makeCanvas(w * scale, h * scale);
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(src, x, y, w, h, 0, 0, c.width, c.height);
    return c;
  }
  /** Greyscale + contrast stretch, in place. Helps OCR on dull scans. */
  function enhanceForOcr(c) {
    const ctx = c.getContext('2d', { willReadFrequently: true });
    const img = ctx.getImageData(0, 0, c.width, c.height);
    const d = img.data, hist = new Uint32Array(256);
    for (let i = 0; i < d.length; i += 4) {
      const g = (d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000 | 0;
      d[i] = g; hist[g]++;
    }
    const total = d.length / 4;
    let lo = 0, hi = 255, acc = 0;
    for (let v = 0; v < 256; v++) { acc += hist[v]; if (acc > total * 0.01) { lo = v; break; } }
    acc = 0;
    for (let v = 255; v >= 0; v--) { acc += hist[v]; if (acc > total * 0.01) { hi = v; break; } }
    if (hi - lo < 30) { lo = 0; hi = 255; }
    const span = hi - lo;
    for (let i = 0; i < d.length; i += 4) {
      let g = (d[i] - lo) * 255 / span;
      g = g < 0 ? 0 : g > 255 ? 255 : g;
      d[i] = d[i + 1] = d[i + 2] = g;
    }
    ctx.putImageData(img, 0, 0);
    return c;
  }

  // ---------------------------------------------------------------- page clean-up before OCR (Phase 7)
  // All steps work on a copy of the page. The original file is never changed.
  function grayOf(c) {
    const d = c.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, c.width, c.height).data;
    const g = new Uint8ClampedArray(c.width * c.height);
    for (let i = 0, j = 0; j < g.length; i += 4, j++) g[j] = (d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000;
    return g;
  }
  function putGray(c, g) {
    const ctx = c.getContext('2d', { willReadFrequently: true });
    const img = ctx.createImageData(c.width, c.height), d = img.data;
    for (let i = 0, j = 0; j < g.length; i += 4, j++) { d[i] = d[i + 1] = d[i + 2] = g[j]; d[i + 3] = 255; }
    ctx.putImageData(img, 0, 0);
  }
  function smallCopy(c, w) {
    const s = makeCanvas(w, Math.max(1, Math.round(c.height * w / c.width)));
    const x = s.getContext('2d', { willReadFrequently: true });
    x.imageSmoothingQuality = 'high'; x.drawImage(c, 0, 0, s.width, s.height);
    return s;
  }
  function otsu(g) {
    const h = new Float64Array(256); for (let i = 0; i < g.length; i++) h[g[i]]++;
    let sum = 0; for (let v = 0; v < 256; v++) sum += v * h[v];
    let sB = 0, wB = 0, best = 0, t = 128;
    for (let v = 0; v < 256; v++) {
      wB += h[v]; if (!wB) continue;
      const wF = g.length - wB; if (!wF) break;
      sB += v * h[v];
      const m = (sB / wB) - ((sum - sB) / wF), bc = wB * wF * m * m;
      if (bc > best) { best = bc; t = v; }
    }
    return t;
  }
  /** Mobile photo: find the paper (bright area) inside a darker background. Returns a box or null. */
  function paperBox(c) {
    const s = smallCopy(c, 300), g = grayOf(s), W = s.width, H = s.height, t = Math.max(otsu(g), 90);
    const rowOk = [], colCnt = new Array(W).fill(0);
    for (let y = 0; y < H; y++) { let n = 0; for (let x = 0; x < W; x++) if (g[y * W + x] > t) n++; rowOk.push(n > W * 0.45); }
    // Phase 16: a thin dark band inside the paper (a box or table line across the page) does not end the paper
    const bridge = Math.max(3, Math.round(H * 0.02));
    for (let y = 0; y < H;) {
      if (rowOk[y]) { y++; continue; }
      let e = y; while (e < H && !rowOk[e]) e++;
      if (y > 0 && e < H && e - y <= bridge) for (let k = y; k < e; k++) rowOk[k] = true;
      y = e;
    }
    let best = [0, -1], cur = -1;
    for (let y = 0; y <= H; y++) {
      if (y < H && rowOk[y]) { if (cur < 0) cur = y; }
      else if (cur >= 0) { if (y - cur > best[1] - best[0]) best = [cur, y - 1]; cur = -1; }
    }
    if (best[1] < 0) return null;
    const [y0, y1] = best;
    for (let y = y0; y <= y1; y++) for (let x = 0; x < W; x++) if (g[y * W + x] > t) colCnt[x]++;
    const rows = y1 - y0 + 1;
    let x0 = 0, x1 = W - 1;
    while (x0 < W && colCnt[x0] < rows * 0.45) x0++;
    while (x1 > x0 && colCnt[x1] < rows * 0.45) x1--;
    const area = (x1 - x0 + 1) * rows / (W * H);
    if (area > 0.92 || area < 0.3) return null;   // no clear background, or not sure: keep the whole picture
    const k = c.width / W, m = 2;
    return { x: Math.max(0, (x0 - m) * k), y: Math.max(0, (y0 - m) * k), w: Math.min(c.width, (x1 - x0 + 1 + 2 * m) * k), h: Math.min(c.height, (rows + 2 * m) * k) };
  }
  /** Even out shadows and uneven light: divide each pixel by the local paper brightness. Returns how uneven it was (0-255). */
  function removeShadow(c) {
    const W = c.width, H = c.height, g = grayOf(c), B = 32;
    const sw = Math.ceil(W / B), sh = Math.ceil(H / B), bg = new Float32Array(sw * sh);
    for (let by = 0; by < sh; by++) for (let bx = 0; bx < sw; bx++) {
      let mx = 0;
      for (let y = by * B; y < Math.min(H, by * B + B); y += 2) for (let x = bx * B; x < Math.min(W, bx * B + B); x += 2) { const v = g[y * W + x]; if (v > mx) mx = v; }
      bg[by * sw + bx] = mx;
    }
    // widen (so text does not count as background), then smooth
    const pass = (src, fn) => { const o = new Float32Array(src.length); for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) { const vals = []; for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) { const yy = Math.min(sh - 1, Math.max(0, y + dy)), xx = Math.min(sw - 1, Math.max(0, x + dx)); vals.push(src[yy * sw + xx]); } o[y * sw + x] = fn(vals); } return o; };
    const sm = pass(pass(bg, v => Math.max(...v)), v => v.reduce((a, b) => a + b, 0) / v.length);
    let lo = 255, hi = 0; for (const v of sm) { if (v < lo) lo = v; if (v > hi) hi = v; }
    if (hi - lo <= 45) return hi - lo;   // even light: nothing to fix (also keeps dark header bars intact)
    for (let y = 0; y < H; y++) {
      const fy = Math.min(sh - 1.001, Math.max(0, y / B - 0.5)), y0 = fy | 0, ty = fy - y0;
      for (let x = 0; x < W; x++) {
        const fx = Math.min(sw - 1.001, Math.max(0, x / B - 0.5)), x0 = fx | 0, tx = fx - x0;
        const a = sm[y0 * sw + x0], b = sm[y0 * sw + x0 + 1], cc = sm[(y0 + 1) * sw + x0], d = sm[(y0 + 1) * sw + x0 + 1];
        const v = (a * (1 - tx) + b * tx) * (1 - ty) + (cc * (1 - tx) + d * tx) * ty;
        g[y * W + x] = Math.min(255, g[y * W + x] * 255 / Math.max(40, v));
      }
    }
    putGray(c, g);
    return hi - lo;
  }
  /** Small tilt of a scan or photo, in degrees (positive = text slopes down to the right). */
  function skewAngle(c) {
    const s = smallCopy(c, 900), g = grayOf(s), W = s.width, H = s.height, t = Math.min(otsu(g), 170);
    // ignore the outer border (edges of the paper or background) and solid lines: only text decides the tilt
    const mx = Math.round(W * 0.04), my = Math.round(H * 0.03), pts = [];
    for (let y = my; y < H - my; y++) {
      const row = [];
      for (let x = mx; x < W - mx; x += 2) if (g[y * W + x] < t) row.push(x);
      if (row.length > (W - 2 * mx) / 2 * 0.5) continue;
      for (const x of row) pts.push(x, y);
    }
    if (pts.length < 400) return 0;
    let best = 0, bestScore = -1;
    for (let a = -10; a <= 10.001; a += 0.25) {
      const tn = Math.tan(a * Math.PI / 180), bins = new Float64Array(H + W);
      for (let i = 0; i < pts.length; i += 2) { const yy = Math.round(pts[i + 1] - pts[i] * tn + W * 0.2); if (yy >= 0 && yy < bins.length) bins[yy]++; }
      let sc = 0; for (let i = 1; i < bins.length; i++) { const d = bins[i] - bins[i - 1]; sc += d * d; }
      if (sc > bestScore) { bestScore = sc; best = a; }
    }
    return best;
  }
  function rotated(c, deg) {
    const r = deg * Math.PI / 180, quarter = Math.abs(deg) === 90 || Math.abs(deg) === 270;
    const o = quarter ? makeCanvas(c.height, c.width) : makeCanvas(c.width, c.height);
    const x = o.getContext('2d', { willReadFrequently: true });
    x.fillStyle = '#fff'; x.fillRect(0, 0, o.width, o.height);
    x.translate(o.width / 2, o.height / 2); x.rotate(r); x.drawImage(c, -c.width / 2, -c.height / 2);
    return o;
  }
  /** Clean-up for OCR: crop photo to the paper, remove shadows, straighten, improve contrast.
   *  Returns {canvas, steps[], photo}. */
  function cleanForOcr(src, isImage) {
    const steps = [];
    let c = src, photo = false, cropBox = null;
    if (isImage) {
      const box = paperBox(c);
      if (box) { c = cropCanvas(c, box.x, box.y, box.w, box.h, 1); steps.push('cropped to the paper edge'); photo = true; cropBox = { x: box.x / src.width, y: box.y / src.height, w: box.w / src.width, h: box.h / src.height }; }
    }
    if (c === src) { c = cropCanvas(src, 0, 0, src.width, src.height, 1); }
    const uneven = removeShadow(c);
    if (uneven > 45) { steps.push('shadows and uneven light removed'); if (isImage) photo = true; }
    const a = skewAngle(c);
    if (Math.abs(a) >= 0.4) { c = rotated(c, -a); steps.push('straightened (tilted ' + Math.abs(a).toFixed(1) + '°)'); }
    return { canvas: c, steps, photo, cropBox };
  }

  // ---------------------------------------------------------------- QR
  function b64urlDecode(s) {
    s = s.replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) s += '=';
    const bin = atob(s);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder('utf-8').decode(bytes);
  }
  /** e-invoice QR is a signed JWT. Read its payload (signature is not verified offline). */
  function decodeEinvoiceQr(text) {
    if (!text) return null;
    const t = text.trim();
    const parts = t.split('.');
    if (parts.length === 3) {
      try {
        const payload = JSON.parse(b64urlDecode(parts[1]));
        let data = payload.data !== undefined ? payload.data : payload;
        if (typeof data === 'string') data = JSON.parse(data);
        if (data && (data.SellerGstin || data.Irn)) return { kind: 'einvoice', data };
      } catch (e) { /* not an e-invoice */ }
    }
    if (/^upi:\/\//i.test(t)) return { kind: 'upi', data: t };
    try {
      const j = JSON.parse(t);
      if (j && (j.SellerGstin || j.Irn)) return { kind: 'einvoice', data: j };
    } catch (e) { }
    return { kind: 'other', data: t.slice(0, 200) };
  }
  function scanQr(canvas) {
    if (!window.jsQR) return null;
    const tryOne = c => {
      const ctx = c.getContext('2d', { willReadFrequently: true });
      const img = ctx.getImageData(0, 0, c.width, c.height);
      const r = jsQR(img.data, c.width, c.height, { inversionAttempts: 'dontInvert' });
      return r ? r.data : null;
    };
    const W = canvas.width, H = canvas.height;
    // whole page first, then the usual QR spots (top-right, top-left, bottom-right) enlarged
    const regions = [
      null,
      [W / 2, 0, W / 2, H / 2], [0, 0, W / 2, H / 2], [W / 2, H / 2, W / 2, H / 2], [0, H / 2, W / 2, H / 2]
    ];
    for (const r of regions) {
      let c = canvas;
      if (r) c = cropCanvas(canvas, r[0], r[1], r[2], r[3], 1.5);
      const t = tryOne(c);
      if (t) return t;
    }
    return null;
  }

  // ---------------------------------------------------------------- PDF text
  /** Text items -> lines. Also fills meta[] (same order as lines): {y, segs:[{t, x0, x1}]} in page fractions. */
  function itemsToLines(items, vw, vh, meta) {
    const its = items.filter(i => i.str && i.str.length).map(i => ({
      s: i.str, x: i.transform[4], y: i.transform[5], w: i.width,
      h: Math.abs(i.height || i.transform[3] || 8)
    }));
    its.sort((a, b) => b.y - a.y || a.x - b.x);
    const rows = [];
    for (const it of its) {
      const tol = Math.max(2, it.h * 0.45);
      let row = rows.find(r => Math.abs(r.y - it.y) <= tol);
      if (!row) { row = { y: it.y, items: [] }; rows.push(row); }
      row.items.push(it);
    }
    rows.sort((a, b) => b.y - a.y);
    const out = [];
    for (const r of rows) {
      r.items.sort((a, b) => a.x - b.x);
      let line = '', end = null, seg = null;
      const segs = [];
      for (const it of r.items) {
        if (!it.s.trim()) { continue; }
        const cw = it.w && it.s.length ? it.w / it.s.length : it.h * 0.5;
        const x1 = it.x + (it.w || cw * it.s.length);
        let brk = end === null;
        if (end !== null) {
          const gap = it.x - end;
          if (gap > Math.max(cw, 3) * 2.2) { line += '   '; brk = true; }
          else if (gap > cw * 0.2 && !/\s$/.test(line)) { line += ' '; if (seg) seg.t += ' '; }
        }
        if (brk) { seg = { t: '', x0: vw ? it.x / vw : 0, x1: 0 }; segs.push(seg); }
        line += it.s; seg.t += it.s; seg.x1 = vw ? x1 / vw : 0;
        end = x1;
      }
      line = line.replace(/\s+$/, '');
      if (!line.trim()) continue;
      out.push(line);
      if (meta) meta.push({ y: vh ? Math.min(1, Math.max(0, 1 - r.y / vh)) : 0, segs: segs.map(s => ({ t: s.t.trim(), x0: +s.x0.toFixed(4), x1: +s.x1.toFixed(4) })).filter(s => s.t) });
    }
    return out;
  }

  // ---------------------------------------------------------------- OCR
  let tessWorkerP = null;
  let ocrProgressCb = null;
  function getOcrWorker() {
    if (IS_FILE) return Promise.reject(new Error('OCR_FILE_MODE'));
    if (!window.Tesseract) return Promise.reject(new Error('OCR library is missing from the libs folder.'));
    if (!tessWorkerP) {
      tessWorkerP = Tesseract.createWorker('eng', 1, {
        workerPath: abs(LIB.tessWorker),
        corePath: abs(LIB.tessCore),
        langPath: abs(LIB.tessLang),
        gzip: true,
        cacheMethod: 'none',
        logger: m => { if (ocrProgressCb && m && typeof m.progress === 'number') ocrProgressCb(m); }
      }).then(async w => {
        await w.setParameters({ preserve_interword_spaces: '1', user_defined_dpi: '300' });
        return w;
      }).catch(e => { tessWorkerP = null; throw e; });
    }
    return tessWorkerP;
  }
  function ocrWordsToLines(words, W, H) {
    const ws = words.filter(w => w.text && w.text.trim()).map(w => ({
      s: w.text, x0: w.bbox.x0, x1: w.bbox.x1, y0: w.bbox.y0, y1: w.bbox.y1, conf: w.confidence
    }));
    ws.sort((a, b) => (a.y0 + a.y1) - (b.y0 + b.y1));
    const rows = [];
    for (const w of ws) {
      const cy = (w.y0 + w.y1) / 2, h = w.y1 - w.y0;
      let row = rows.find(r => Math.abs(r.cy - cy) <= Math.max(6, Math.min(h, r.h) * 0.5));
      if (!row) { row = { cy, h, words: [] }; rows.push(row); }
      row.words.push(w);
    }
    rows.sort((a, b) => a.cy - b.cy);
    let confSum = 0, confN = 0;
    const meta = [];
    const lines = rows.map(r => {
      r.words.sort((a, b) => a.x0 - b.x0);
      let out = '', end = null, seg = null, lineConf = 0;
      const segs = [];
      for (const w of r.words) {
        confSum += w.conf; confN++; lineConf += w.conf;
        const cw = (w.x1 - w.x0) / Math.max(1, w.s.length);
        const brk = end === null || (w.x0 - end > cw * 2.5);
        if (end !== null) out += brk ? '   ' : ' ';
        if (brk) { seg = { t: '', x0: W ? w.x0 / W : 0, x1: 0 }; segs.push(seg); } else seg.t += ' ';
        out += w.s; seg.t += w.s; seg.x1 = W ? w.x1 / W : 0; end = w.x1;
      }
      meta.push({ y: H ? r.cy / H : 0, y0: H ? Math.min(...r.words.map(w => w.y0)) / H : 0, y1: H ? Math.max(...r.words.map(w => w.y1)) / H : 0, c: Math.round(lineConf / Math.max(1, r.words.length)), segs: segs.map(s => ({ t: s.t, x0: +s.x0.toFixed(4), x1: +s.x1.toFixed(4) })) });
      return out;
    });
    // signs of handwriting: many uncertain words, and words in one line not sitting on a straight baseline
    const devs = [];
    for (const r of rows) {
      if (r.words.length < 3) continue;
      const hs = r.words.map(w => w.y1 - w.y0).sort((a, b) => a - b), hm = hs[hs.length >> 1] || 1;
      const ys = r.words.map(w => w.y1), mean = ys.reduce((a, b) => a + b, 0) / ys.length;
      devs.push(Math.sqrt(ys.reduce((a, b) => a + (b - mean) * (b - mean), 0) / ys.length) / hm);
    }
    devs.sort((a, b) => a - b);
    const hw = { n: ws.length, low: ws.filter(w => w.conf < 50).length, dev: devs.length ? devs[devs.length >> 1] : 0, rows: devs.length };
    return { lines, meta, conf: confN ? confSum / confN : 0, hw };
  }
  async function ocrCanvas(canvas, onProgress) {
    const w = await getOcrWorker();
    ocrProgressCb = onProgress;
    enhanceForOcr(canvas);
    const res = await w.recognize(canvas, { rotateAuto: true });
    ocrProgressCb = null;
    const d = res.data;
    if (d.words && d.words.length) return ocrWordsToLines(d.words, canvas.width, canvas.height);
    const ls = (d.text || '').split('\n').filter(l => l.trim());
    return { lines: ls, meta: ls.map(() => ({ y: 0, segs: [] })), conf: d.confidence || 0 };
  }

  /** Full-page OCR with clean-up. If the result is poor, the page may be upside down or sideways:
   *  a smaller copy is tried at 90°, 180° and 270°, and the best direction is used. */
  /** Phase 16: a copy of the page with long straight box / table lines erased (they confuse OCR on faded photos). */
  function withoutRules(c) {
    const W = c.width, H = c.height, g = grayOf(c), t = Math.min(otsu(g) + 10, 200);
    const out = new Uint8ClampedArray(g);
    const minH = Math.round(W * 0.12), minV = Math.round(H * 0.04);
    for (let y = 0; y < H; y++) {
      let run = 0;
      for (let x = 0; x <= W; x++) {
        const dark = x < W && g[y * W + x] < t;
        if (dark) run++;
        else { if (run >= minH) for (let k = x - run; k < x; k++) out[y * W + k] = 255; run = 0; }
      }
    }
    for (let x = 0; x < W; x++) {
      let run = 0;
      for (let y = 0; y <= H; y++) {
        const dark = y < H && g[y * W + x] < t;
        if (dark) run++;
        else { if (run >= minV) for (let k = y - run; k < y; k++) out[k * W + x] = 255; run = 0; }
      }
    }
    const n = makeCanvas(W, H); putGray(n, out); return n;
  }
  /** Phase 16: lines of OCR "noise" such as "OR OOO RRR EEE" (box borders read as letters). */
  function noisyRead(r) {
    return r.lines.some(l => { const t = l.trim().split(/\s+/); return t.length >= 6 && t.filter(w => /^[OREIL0|_\-—=~:.]+$/i.test(w)).length / t.length >= 0.7; });
  }
  const isNoiseLine = l => { const t = l.trim().split(/\s+/); return t.length >= 3 && t.filter(w => /^[OREIL0|_\-—=~:.]+$/i.test(w)).length / t.length >= 0.7; };
  /**
   * Phase 16: the reading engine sometimes skips a whole boxed block (Tally "Invoice No. / Dated" header) on a faded photo.
   * Parts of the page with ink but no text read are cut out, enlarged and read again on their own.
   */
  async function fillGaps(c, r) {
    if (!r.meta || r.meta.length !== r.lines.length) return false;
    const keep = r.lines.map((l, i) => !isNoiseLine(l));
    const lines = r.lines.filter((l, i) => keep[i]), meta = r.meta.filter((m, i) => keep[i]);
    const ys = meta.map(m => m.y).filter(y => y > 0).sort((a, b) => a - b);
    const gaps = [];
    let prev = 0;
    for (const y of ys.concat([1])) { if (y - prev > 0.1) gaps.push([prev + 0.005, y - 0.005]); prev = y; }
    let added = 0;
    for (const [g0, g1] of gaps.slice(0, 3)) {
      const y0 = Math.round(g0 * c.height), h = Math.round((g1 - g0) * c.height);
      if (h < 20) continue;
      const band = cropCanvas(c, 0, y0, c.width, h, 1);
      if (inkRatio(band) < 0.01) continue;
      const s = Math.min(2, 3000 / c.width);
      const big = cropCanvas(c, 0, y0, c.width, h, s);
      let r2;
      try { r2 = await ocrCanvas(big); } catch (e) { break; }
      r2.lines.forEach((l, i) => {
        if (!l.trim() || isNoiseLine(l) || (r2.meta[i] && r2.meta[i].c < 45)) return;
        lines.push(l); meta.push(Object.assign({}, r2.meta[i], { y: g0 + (r2.meta[i] ? r2.meta[i].y : 0.5) * (g1 - g0) }));
        added++;
      });
      if (r2.hw && r.hw) { r.hw.n += r2.hw.n; r.hw.low += r2.hw.low; }
    }
    if (!added) return false;
    const order = meta.map((m, i) => i).sort((a, b) => meta[a].y - meta[b].y);
    r.lines = order.map(i => lines[i]); r.meta = order.map(i => meta[i]);
    return true;
  }
  /**
   * Phase 16: "Invoice No." / "Dated" found, but the value printed under it was missed (bold text on a faded photo).
   * Only the small area under the label is cut out, enlarged and read again.
   */
  const RE_LABELS = [/\b(?:tax\s*)?(?:invoice|inv|bill|document|doc)\.?\s*(?:no|number|#)\b/i, /\b(?:(?:invoice|inv|bill|document|doc)\.?\s*date|dated?)\b/i];
  async function rereadUnderLabels(c, r) {
    if (!r.meta || r.meta.length !== r.lines.length) return false;
    let added = 0;
    for (let i = 0; i < r.lines.length && i < 40; i++) {
      const m = r.meta[i];
      if (!m.segs || !m.segs.length || /\b(order|ack|e-?way|challan|due|delivery)\b/i.test(r.lines[i])) continue;
      const found = [];
      m.segs.forEach((sg, si) => {
        if (!RE_LABELS.some(re => re.test(sg.t)) || /\d/.test(sg.t)) return;   // a label alone, no value next to it
        if (m.segs[si + 1] && /\d/.test(m.segs[si + 1].t)) return;              // the value is on the same line
        const below = r.meta.slice(i + 1, i + 3).some(n => n.y - m.y < 0.04 && (n.segs || []).some(g => g.x0 < sg.x1 + 0.02 && g.x1 > sg.x0 - 0.02 && /\d/.test(g.t)));
        if (below) return;
        const next = m.segs[si + 1];
        found.push({ x0: Math.max(0, sg.x0 - 0.01), x1: Math.min(1, next ? next.x0 - 0.005 : sg.x0 + 0.25) });
      });
      if (!found.length) continue;
      const segs = [];
      for (const f of found) {
        const box = { x0: f.x0 * c.width, x1: f.x1 * c.width, y0: (m.y + 0.006) * c.height, y1: (m.y + 0.03) * c.height };
        let ws = [];
        try { ws = await pickOcrBox(c, box); } catch (e) { return added > 0; }
        ws = ws.map(w => Object.assign(w, { s: w.s.replace(/^[|\[\]{}!]+|[|\[\]{}!]+$/g, '') })).filter(w => w.conf >= 40 && w.s);   // box borders read as "|"
        const t = ws.map(w => w.s).join(' ').trim();
        if (/\d/.test(t)) segs.push({ t, x0: +(Math.min(...ws.map(w => w.x0)) / c.width).toFixed(4), x1: +(Math.max(...ws.map(w => w.x1)) / c.width).toFixed(4), y: Math.min(...ws.map(w => w.y0)) / c.height });
      }
      if (!segs.length) continue;
      const y = segs.reduce((a, g) => a + g.y, 0) / segs.length + 0.005;
      r.lines.splice(i + 1, 0, segs.map(g => g.t).join('   '));
      r.meta.splice(i + 1, 0, { y, c: 80, segs: segs.map(g => ({ t: g.t, x0: g.x0, x1: g.x1 })) });
      added++; i++;
    }
    return added > 0;
  }
  const knownWords = r => (r.lines.join(' ').match(/\b(invoice|total|gst|gstin|date|dated|amount|rate|qty|tax|bill|hsn|sac|value|no)\b/gi) || []).length;
  async function ocrPage(src, isImage, onProgress, notes, label) {
    const cl = cleanForOcr(src, isImage);
    if (cl.steps.length) notes.push(label + ': ' + cl.steps.join(', ') + ' before reading.');
    let r = await ocrCanvas(cropCanvas(cl.canvas, 0, 0, cl.canvas.width, cl.canvas.height, 1), onProgress);
    // a page the right way up shows ordinary invoice words; if none are found, try turning it
    let turnedDeg = 0;
    const known = (r.lines.join(' ').match(/\b(invoice|total|gst|gstin|date|amount|rate|qty|tax|bill|hsn|sac|value|no)\b/gi) || []).length;
    if (known < 3) {
      const small = smallCopy(cl.canvas, Math.min(1400, cl.canvas.width));
      let best = { deg: 0, conf: r.conf };
      for (const deg of [180, 90, 270]) {
        try { const t = await ocrCanvas(rotated(small, deg)); if (t.conf > best.conf + 10) best = { deg, conf: t.conf }; } catch (e) { break; }
      }
      if (best.deg) {
        r = await ocrCanvas(rotated(cl.canvas, best.deg), onProgress); turnedDeg = best.deg;
        notes.push(label + ' was ' + (best.deg === 180 ? 'upside down' : 'sideways') + ' and was turned automatically before reading.');
      }
    }
    let rulesOff = false;
    if (noisyRead(r) || (r.conf !== null && r.conf < 82)) {
      try {
        const r2 = await ocrCanvas(turnedDeg ? rotated(withoutRules(cl.canvas), turnedDeg) : withoutRules(cl.canvas));
        if (knownWords(r2) + (noisyRead(r2) ? 0 : 3) + r2.conf / 20 > knownWords(r) + (noisyRead(r) ? 0 : 3) + r.conf / 20) { r = r2; rulesOff = true; }
      } catch (e) { console.error(e); }
    }
    if (!turnedDeg) { try { if (await fillGaps(cl.canvas, r)) notes.push(label + ': some parts of the page were read again, enlarged.'); } catch (e) { console.error(e); }
      try { if (await rereadUnderLabels(cl.canvas, r)) notes.push(label + ': the area under "Invoice No." / "Dated" was read again, enlarged.'); } catch (e) { console.error(e); } }
    r.photo = cl.photo;
    // positions of the lines on the original page (used to highlight a field in the review screen)
    const turned = notes.length && /upside down/.test(notes[notes.length - 1]) && notes[notes.length - 1].startsWith(label + ' was');
    const sideways = notes.length && /sideways/.test(notes[notes.length - 1]) && notes[notes.length - 1].startsWith(label + ' was');
    const b = cl.cropBox || { x: 0, y: 0, w: 1, h: 1 };
    r.meta = r.meta.map(m => {
      if (sideways) return Object.assign({}, m, { y: 0, y0: 0, y1: 0, segs: m.segs.map(x => Object.assign({}, x, { x0: 0, x1: 0 })) });
      let y = m.y, segs = m.segs.map(x => ({ t: x.t, x0: x.x0, x1: x.x1 }));
      let y0 = m.y0, y1 = m.y1;
      if (turned) { y = 1 - y; segs = segs.map(x => ({ t: x.t, x0: 1 - x.x1, x1: 1 - x.x0 })); if (y0 !== undefined) { const a = 1 - y1; y1 = 1 - y0; y0 = a; } }
      if (y0 !== undefined) { y0 = b.y + y0 * b.h; y1 = b.y + y1 * b.h; }
      return Object.assign({}, m, { y: b.y + y * b.h, y0, y1, segs: segs.map(x => ({ t: x.t, x0: b.x + x.x0 * b.w, x1: b.x + x.x1 * b.w })) });
    });
    if (rulesOff) notes.push(label + ': box and table lines were removed before reading.');
    return r;
  }
  /** "Check OCR Setup": confirm the reading engine and English language file work, offline.
   *  Reads a small test picture drawn here (nothing is loaded from outside this PC). */
  async function checkOcr() {
    const res = { ok: false, items: [] };
    const item = (ok, text) => res.items.push({ ok, text });
    if (IS_FILE) { item(false, 'The tool was opened by double-clicking index.html. OCR works only when the tool is opened with "Start Tool.bat".'); return res; }
    item(!!window.Tesseract, 'Reading engine (Tesseract OCR 5.1.1) loaded from the tool\'s own "libs" folder');
    for (const [label, path] of [['Engine worker file', LIB.tessWorker], ['English language file', LIB.tessLang + '/eng.traineddata.gz']]) {
      let ok = false;
      try { const r = await fetch(abs(path), { cache: 'no-store' }); ok = r.ok; if (r.body) r.body.cancel(); } catch (e) { ok = false; }
      item(ok, label + (ok ? ' found on this PC' : ' is MISSING from the libs folder'));
    }
    const csp = document.querySelector('meta[http-equiv="Content-Security-Policy"]');
    item(!!csp && /connect-src 'self'/.test(csp.content), 'Internet blocked: the tool\'s security setting allows connections only to this PC');
    const c = makeCanvas(1500, 330), x = c.getContext('2d');
    x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.fillStyle = '#000'; x.font = '44px Arial';
    const want = ['TAX INVOICE No. INV-2026/108', 'GSTIN 27AAACZ9999Q1ZU', 'Total Rs. 1,18,000.00'];
    want.forEach((t, i) => x.fillText(t, 40, 80 + i * 90));
    const t0 = performance.now();
    try {
      const r = await ocrCanvas(c);
      const got = r.lines.join(' ').replace(/\s+/g, ' ');
      const sec = ((performance.now() - t0) / 1000).toFixed(1);
      const ok = /27AAACZ9999Q1ZU/.test(got.replace(/\s/g, '')) && /1,?18,?000\.00/.test(got);
      item(ok, 'Test reading ' + (ok ? 'correct' : 'NOT correct') + ' in ' + sec + ' seconds (engine certainty ' + Math.round(r.conf) + '%). Read: "' + got.slice(0, 120) + '"');
    } catch (e) { item(false, 'The test reading failed: ' + e.message); }
    if (window.HW) { try { for (const it of await HW.check()) res.items.push(it); } catch (e) { res.items.push({ ok: false, optional: true, text: 'Handwriting reader check failed: ' + e.message }); } }
    res.ok = res.items.every(i => i.ok || i.optional);
    return res;
  }
  /** A text layer that is only symbols (bad fonts) is not usable: such a page is read with OCR. */
  function usableText(pl) {
    const s = pl.join('').replace(/\s/g, '');
    if (s.length <= 40) return false;
    const good = (s.match(/[A-Za-z0-9₹.,:\/\-()%]/g) || []).length / s.length;
    const words = (pl.join(' ').match(/[A-Za-z]{3,}/g) || []).length;
    return good >= 0.6 && words >= 3;
  }

  // ---------------------------------------------------------------- read a file
  /**
   * Returns {lines, method, qr, pages, ocrConf, notes}
   * onStep(text, fraction) reports progress inside one file.
   */
  /** Share of dark pixels on a page (0 = completely blank). Uses a small copy of the page. */
  function inkRatio(c) {
    const w = Math.min(400, c.width), h = Math.max(1, Math.round(c.height * w / c.width));
    const s = makeCanvas(w, h), x = s.getContext('2d');
    x.fillStyle = '#fff'; x.fillRect(0, 0, w, h); x.drawImage(c, 0, 0, w, h);
    const d = x.getImageData(0, 0, w, h).data;
    // Phase 16: "ink" is anything clearly darker than the paper itself (a faded photo on grey paper is not blank)
    const lum = new Uint8Array(w * h);
    const hist = new Uint32Array(256);
    for (let k = 0, n = 0; k < d.length; k += 4, n++) { const v = Math.round(d[k] * 0.299 + d[k + 1] * 0.587 + d[k + 2] * 0.114); lum[n] = v; hist[v]++; }
    let acc = 0, paper = 255;
    for (let v = 0; v < 256; v++) { acc += hist[v]; if (acc >= lum.length * 0.6) { paper = v; break; } }
    const cut = Math.max(150, paper - 55);
    let ink = 0;
    for (let n = 0; n < lum.length; n++) if (lum[n] < cut) ink++;
    return ink / (w * h);
  }
  const BLANK_INK = 0.003;
  const coded = (msg, code) => Object.assign(new Error(msg), { code });

  async function readFile(file, onStep, opts) {
    opts = opts || {};
    const notes = [];
    let blankPages = 0, scanPages = 0, ocrFailed = false, isPhoto = false;
    const hwAll = { n: 0, low: 0, devs: [] };
    const addHw = r => { if (r.hw) { hwAll.n += r.hw.n; hwAll.low += r.hw.low; if (r.hw.rows >= 3) hwAll.devs.push(r.hw.dev); } };
    const turn = c => opts.rotate ? rotated(c, opts.rotate) : c;
    const pageTypes = [];
    const name = (file.name || '').toLowerCase();
    const isPdf = file.type === 'application/pdf' || name.endsWith('.pdf');
    let lines = [], method = '', qr = null, pages = 0, ocrConf = null, headerLines = [], headerLayout = [];
    const layout = [];
    const qrByPage = {};   // Phase 20: e-invoice QR of each page (a PDF can hold several invoices)
    const qrFrom = (c, pg) => {
      const t = scanQr(c);
      if (!t) return;
      const d = decodeEinvoiceQr(t);
      if (d.kind === 'einvoice') qrByPage[pg || 1] = d.data;
      if (qr && qr.kind === 'einvoice') return;
      if (d.kind === 'einvoice') qr = d;
      else if (!qr) { qr = d; }
    };

    if (isPdf) {
      onStep('Opening PDF', 0.05);
      const buf = await file.arrayBuffer();
      let pdf;
      try {
        const src = { data: new Uint8Array(buf), isEvalSupported: false };
        if (opts.password) src.password = opts.password;   // used for this reading only, never stored
        pdf = await pdfjsLib.getDocument(src).promise;
      } catch (e) {
        if (e && (e.name === 'PasswordException' || /password/i.test(e.name + e.message))) {
          if (e.code === 2) throw coded('The password typed for this PDF is not correct.', 'badpassword');
          throw coded('This PDF is locked with a password.', 'password');
        }
        throw coded('This PDF could not be opened. It may be damaged.', 'damaged');
      }
      pages = pdf.numPages;
      // Phase 20: up to 50 pages (one PDF may hold many invoices); or only the pages of one invoice
      const first = opts.pageRange ? Math.max(1, opts.pageRange[0]) : 1;
      const maxPages = opts.pageRange ? Math.min(pages, opts.pageRange[1]) : Math.min(pages, MAX_PAGES);
      if (!opts.pageRange && pages > MAX_PAGES) notes.push('Only the first ' + MAX_PAGES + ' pages of this PDF were read.');
      const textPages = [];
      let anyOcr = false, anyText = false;
      for (let p = first; p <= maxPages; p++) {
        const page = await pdf.getPage(p);
        onStep('Reading page ' + p + ' of ' + maxPages, 0.1 + 0.8 * (p - 1) / maxPages);
        const tc = await page.getTextContent();
        const vp1 = page.getViewport({ scale: 1 });
        const pmeta = [];
        const pl = itemsToLines(tc.items, vp1.width, vp1.height, pmeta);
        const chars = pl.join('').replace(/\s/g, '').length;
        const hasText = usableText(pl);
        if (chars > 40 && !hasText) notes.push('The text inside page ' + p + ' of this PDF is garbled (unreadable characters), so the page was read with OCR instead.');
        // QR: look on page 1 and the last page; in a PDF of several pages, on every page that starts an invoice
        let canvas = null;
        const startLike = p === first || looksLikeInvoiceStart(pl);
        if (p === first || p === maxPages || !hasText || startLike) {
          // drawn at about 216 DPI: tested on real scans, enlarging further only blows up the scan's own
          // dots and reads worse; the reading engine is told the page is 300 DPI
          canvas = await renderPdfPage(page, 3);
          if (p === first || p === maxPages || startLike) { onStep('Looking for e-invoice QR code', 0.1 + 0.8 * (p - 0.7) / maxPages); qrFrom(canvas, p); }
        }
        // Many letterheads are pictures: the supplier GSTIN in the header is not in the PDF text.
        // If no GSTIN is found above the buyer section, read the top of the page with OCR (page 1, and each page that starts an invoice).
        if (startLike && hasText && canvas && needsHeaderOcr(pl)) {
          if (IS_FILE) notes.push('The supplier GSTIN may be inside the letterhead picture. Reading it needs OCR, which works only when the tool is opened with "Start Tool.bat".');
          else {
            onStep('Reading the page header (letterhead) with OCR', 0.1 + 0.8 * (p - 0.6) / maxPages);
            try {
              const top = cropCanvas(canvas, 0, 0, canvas.width, Math.round(canvas.height * 0.22), 1);
              const r = await ocrCanvas(top);
              r.lines.forEach((l, i) => { if (l.trim()) { headerLines.push(l); const m = r.meta[i] || { y: 0, segs: [] }; headerLayout.push({ p, y: m.y * 0.22, c: m.c, segs: m.segs.map(s => Object.assign({}, s)) }); } });
            } catch (e) { notes.push('The page header could not be read with OCR: ' + e.message); }
          }
        }
        if (hasText) { textPages.push(...pl); pmeta.forEach(m => layout.push(Object.assign({ p }, m))); anyText = true; pageTypes.push('Digital'); }
        else if ((scanPages++, inkRatio(canvas) < BLANK_INK)) { blankPages++; notes.push('Page ' + p + ' is blank.'); pageTypes.push('Blank'); }
        else {
          anyOcr = true; pageTypes.push('Scanned');
          onStep('Page ' + p + ' is scanned. Cleaning the image and running OCR (this can take 20-60 seconds)', 0.1 + 0.8 * (p - 0.5) / maxPages);
          try {
            const r = await ocrPage(turn(canvas), false, m => {
              if (m.status === 'recognizing text') onStep('OCR on page ' + p + ': ' + Math.round(m.progress * 100) + '%', 0.1 + 0.8 * (p - 1 + m.progress) / maxPages);
            }, notes, 'Page ' + p);
            addHw(r);
            textPages.push(...r.lines);
            r.lines.forEach((l, i) => layout.push(Object.assign({ p }, r.meta[i] || { y: 0, segs: [] })));
            ocrConf = ocrConf === null ? r.conf : Math.min(ocrConf, r.conf);
          } catch (e) {
            ocrFailed = true;
            if (e.message === 'OCR_FILE_MODE') notes.push('Page ' + p + ' is a scanned image. OCR does not work when the tool is opened by double-clicking index.html. Please close it and open the tool with "Start Tool.bat".');
            else notes.push('OCR failed on page ' + p + ': ' + e.message);
          }
        }
        page.cleanup();
      }
      lines = textPages;
      method = anyText && anyOcr ? 'PDF text + OCR' : anyText ? (headerLines.length ? 'PDF text + header OCR' : 'PDF text') : 'OCR';
      await pdf.destroy();
    } else {
      onStep('Opening image', 0.05);
      let canvas;
      try { canvas = await imageFileToCanvas(file, 3500); }
      catch (e) { throw coded('This image could not be opened. It may be damaged.', 'damaged'); }
      pages = 1; scanPages = 1;
      onStep('Looking for e-invoice QR code', 0.15);
      qrFrom(canvas, 1);
      if (!qr && inkRatio(canvas) < BLANK_INK) blankPages = 1;
      else onStep('Running OCR (this can take 20-60 seconds)', 0.25);
      if (!blankPages) try {
        const r = await ocrPage(turn(canvas), true, m => {
          if (m.status === 'recognizing text') onStep('OCR: ' + Math.round(m.progress * 100) + '%', 0.25 + 0.65 * m.progress);
        }, notes, 'The picture');
        lines = r.lines; ocrConf = r.conf; isPhoto = r.photo; addHw(r);
        r.lines.forEach((l, i) => layout.push(Object.assign({ p: 1 }, r.meta[i] || { y: 0, segs: [] })));
      } catch (e) {
        ocrFailed = true;
        if (e.message === 'OCR_FILE_MODE') notes.push('This is an image. OCR does not work when the tool is opened by double-clicking index.html. Please close it and open the tool with "Start Tool.bat".');
        else notes.push('OCR failed: ' + e.message);
      }
      method = 'OCR';
      pageTypes.push(blankPages ? 'Blank' : isPhoto ? 'Photo' : 'Scanned');
    }
    // what kind of document this is: Digital / Scanned / Photo / Mixed (shown as a badge)
    const kinds = [...new Set(pageTypes.filter(t => t !== 'Blank'))];
    const source = !kinds.length ? (isPdf ? 'Scanned' : 'Photo') : kinds.length === 1 ? kinds[0] : 'Mixed';
    if (qr && qr.kind === 'einvoice') method = 'QR code + ' + method;
    if (qr && qr.kind === 'upi') notes.push('The QR code on this invoice is a UPI payment code, not an e-invoice QR code.');
    const blank = !lines.some(l => l && l.trim()) && scanPages > 0 && blankPages === scanPages;
    return { lines, layout, headerLines, headerLayout, method, qr: qr && qr.kind === 'einvoice' ? qr.data : null, qrByPage, pageRange: opts.pageRange || null, pages, ocrConf, notes, blank, ocrFailed, source, pageTypes,
      hw: hwAll.n ? { lowShare: +(hwAll.low / hwAll.n).toFixed(3), dev: hwAll.devs.length ? +Math.max(...hwAll.devs).toFixed(3) : 0 } : null, rotate: opts.rotate || 0 };
  }

  // ---------------------------------------------------------------- parsing helpers
  const MONEY_RE = /\(?-?(?:₹|Rs\.?\s*|INR\s*)?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?\)?(?!\s*%)(?![\d%])/g;
  function moneyTokens(s) {
    const out = [];
    let m;
    MONEY_RE.lastIndex = 0;
    while ((m = MONEY_RE.exec(s))) {
      const raw = m[0];
      // skip things that are part of dates, GSTINs, codes
      const before = s.slice(Math.max(0, m.index - 1), m.index);
      if (/[A-Za-z\/\-]/.test(before) && !/^\(/.test(raw)) continue;
      const after = s.slice(m.index + raw.length, m.index + raw.length + 1);
      if (/[\/A-Za-z]/.test(after) && !/^\s/.test(after)) continue;
      const v = G.num(raw);
      if (v !== null) out.push({ v, raw, i: m.index });
    }
    return out;
  }
  function lastMoney(s) {
    const t = moneyTokens(s);
    return t.length ? t[t.length - 1].v : null;
  }
  function segments(line) { return line.split(/\s{3,}/); }

  /** Find a value right after a label on the same line, or on the next line. */
  function labelValue(lines, labelRe, valueRe, opts) {
    opts = opts || {};
    for (let i = 0; i < lines.length; i++) {
      const L = lines[i];
      const m = labelRe.exec(L);
      if (!m) continue;
      if (opts.exclude && opts.exclude.test(L.slice(Math.max(0, m.index - 20), m.index + m[0].length))) continue;
      const rest = L.slice(m.index + m[0].length);
      const need = opts.need || (() => true);   // Phase 16: a value that fails the test (e.g. the word "Dated") is skipped
      const v = valueRe.exec(rest);
      if (v && need(v[1] !== undefined ? v[1] : v[0])) return { value: v[1] !== undefined ? v[1] : v[0], line: i };
      for (let k = 1; k <= (opts.lookahead === undefined ? 1 : opts.lookahead) && i + k < lines.length; k++) {
        const v2 = valueRe.exec(lines[i + k]);
        if (v2 && need(v2[1] !== undefined ? v2[1] : v2[0])) return { value: v2[1] !== undefined ? v2[1] : v2[0], line: i + k };
      }
    }
    return null;
  }

  /**
   * Phase 16: a label printed in a box or a table header with its value BELOW it, in the same column
   * (Tally "Invoice No. | Dated" boxes, "Invoice Number | Invoice Date | Due Date" bands).
   */
  function valueBelow(lines, layout, labelRe, valueRe, opts) {
    opts = opts || {};
    const lay = layout && layout.length === lines.length ? layout : null;
    const need = opts.need || (() => true);
    for (let i = 0; i < lines.length; i++) {
      const L = lines[i];
      const m = labelRe.exec(L);
      if (!m) continue;
      if (opts.exclude && opts.exclude.test(L.slice(Math.max(0, m.index - 20), m.index + m[0].length))) continue;
      const segs = segments(L);
      let si = 0, pos = 0;
      for (let s = 0; s < segs.length; s++) { const at = L.indexOf(segs[s], pos); if (m.index >= at && m.index < at + segs[s].length) { si = s; break; } pos = at + segs[s].length; }
      const hs = lay && lay[i].segs && lay[i].segs.length === segs.length ? lay[i].segs[si] : null;
      for (let k = 1; k <= (opts.depth || 4) && i + k < lines.length; k++) {
        const j = i + k;
        if (lay && (lay[j].p !== lay[i].p || (lay[j].y - lay[i].y) > 0.08)) break;
        let cands = [];
        if (hs && lay[j].segs && lay[j].segs.length && hs.x0 !== undefined) {
          cands = lay[j].segs.filter(g => g.x0 < hs.x1 + 0.02 && g.x1 > hs.x0 - 0.02)
            .sort((a, b) => Math.abs(a.x0 - hs.x0) - Math.abs(b.x0 - hs.x0)).map(g => g.t);
        } else {
          const sj = segments(lines[j]);
          if (sj.length === segs.length) cands = [sj[si]];
        }
        for (const t of cands) {
          if (labelRe.test(t)) continue;
          const v = valueRe.exec(t);
          if (v) { const val = v[1] !== undefined ? v[1] : v[0]; if (need(val)) return { value: val, line: j }; }
        }
      }
    }
    return null;
  }
  /** Phase 16: CGST / SGST / IGST read from the tax summary table (header row, amounts in the rows below). */
  function taxFromTable(lines, layout) {
    const lay = layout && layout.length === lines.length ? layout : null;
    const isAmt = t => /^\s*(?:rs\.?|₹|inr)?\s*\d[\d,]*(?:\.\d{1,2})?\s*$/i.test(t);
    for (let i = 0; i < lines.length; i++) {
      const L = lines[i];
      if (/\d[\d,]*\.\d{2}/.test(L)) continue;               // a header row has no amounts
      const segs = lay && lay[i].segs && lay[i].segs.length ? lay[i].segs.map(g => g.t) : segments(L);
      const cols = {};
      for (const t of TAX_LABELS) {
        if (t.k === 'cess') continue;
        const hit = x => { t.re.lastIndex = 0; return t.re.test(x); };
        let s = segs.findIndex(x => hit(x) && /\b(amt|amount|value)\b/i.test(x));
        if (s < 0) {
          const s0 = segs.findIndex(hit);
          if (s0 >= 0) s = /%|rate/i.test(segs[s0]) ? (segs[s0 + 1] && /^\s*(tax\s*)?(amt|amount)\.?\s*$/i.test(segs[s0 + 1]) ? s0 + 1 : -1) : s0;
        }
        if (s >= 0) cols[t.k] = s;
      }
      const keys = Object.keys(cols);
      if (!keys.length) continue;
      const sums = {}; keys.forEach(k => sums[k] = 0);
      let rows = 0;
      for (let j = i + 1; j < Math.min(lines.length, i + 12); j++) {
        if (lay && lay[j].p !== lay[i].p) break;
        const rowSegs = lay && lay[j].segs ? lay[j].segs : null;
        const sj = rowSegs ? rowSegs.map(g => g.t) : segments(lines[j]);
        const isTotal = /^\s*total\b/i.test(lines[j]);
        const got = {};
        for (const k of keys) {
          let t = null;
          if (rowSegs && lay[i].segs && lay[i].segs[cols[k]] && lay[i].segs[cols[k]].x0 !== undefined) {
            const h = lay[i].segs[cols[k]];
            const c = rowSegs.filter(g => g.x0 < h.x1 + 0.015 && g.x1 > h.x0 - 0.015 && isAmt(g.t));
            if (c.length) t = c.sort((a, b) => Math.abs((a.x0 + a.x1) - (h.x0 + h.x1)) - Math.abs((b.x0 + b.x1) - (h.x0 + h.x1)))[0].t;
          } else if (sj.length === segs.length && isAmt(sj[cols[k]])) t = sj[cols[k]];
          if (t !== null) { const v = G.num(t.replace(/rs\.?|₹|inr/ig, '')); if (v !== null) got[k] = v; }
        }
        if (!Object.keys(got).length) { if (rows) break; else continue; }
        if (isTotal) { keys.forEach(k => { if (got[k] !== undefined) sums[k] = got[k]; }); rows++; break; }
        keys.forEach(k => { if (got[k] !== undefined) sums[k] = G.round2(sums[k] + got[k]); });
        rows++;
      }
      if (rows && keys.some(k => sums[k] > 0)) return sums;
    }
    return null;
  }

  const OCR_DIGIT = { O: '0', D: '0', Q: '0', I: '1', L: '1', S: '5', B: '8', Z: '2', G: '6' };
  const OCR_ALPHA = { '0': 'O', '1': 'I', '5': 'S', '8': 'B', '2': 'Z', '6': 'G' };
  /** Repair OCR mistakes in a 15-char GSTIN-like token. */
  function repairGstin(tok) {
    if (tok.length !== 15) return null;
    const pat = 'DDAAAAADDDDAXZX'; // D digit, A letter, X any, Z = 'Z'
    let out = '';
    for (let i = 0; i < 15; i++) {
      let c = tok[i];
      if (pat[i] === 'D' && !/\d/.test(c)) c = OCR_DIGIT[c] || c;
      if (pat[i] === 'A' && !/[A-Z]/.test(c)) c = OCR_ALPHA[c] || c;
      if (pat[i] === 'Z' && c === '2') c = 'Z';
      out += c;
    }
    if (/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$/.test(out)) return out;
    // Phase 16: ONE character still in the wrong form (e.g. "E" where a digit must be): try each possible
    // character and keep the result only if exactly one choice passes the GSTIN check digit
    const badAt = [];
    for (let i = 0; i < 15; i++) {
      const c = out[i], want = pat[i];
      if ((want === 'D' && !/\d/.test(c)) || (want === 'A' && !/[A-Z]/.test(c)) || (want === 'Z' && c !== 'Z') || ((want === 'X') && !/[0-9A-Z]/.test(c))) badAt.push(i);
    }
    if (badAt.length !== 1) return null;
    const i = badAt[0], pool = pat[i] === 'D' ? '0123456789' : pat[i] === 'A' ? 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' : pat[i] === 'Z' ? 'Z' : '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    const ok = [...pool].map(ch => out.slice(0, i) + ch + out.slice(i + 1)).filter(g => G.checkGstin(g).ok);
    return ok.length === 1 ? ok[0] : null;
  }
  function findGstins(lines, ocr) {
    const found = []; // {g, line, idx}
    lines.forEach((L, li) => {
      const up = L.toUpperCase();
      let m;
      const re = new RegExp(G.GSTIN_FIND_RE.source, 'g');
      while ((m = re.exec(up))) found.push({ g: m[0], line: li, idx: m.index, repaired: false });
      // Phase 19: GSTIN printed with spaces, dashes or dots ("27 AAICV 3281 H1Z2"), or glued to a word ("GSTIN27AAI…").
      // Read by its structure (2 digits, PAN, 1 character, Z, check character); kept only if the check character is right.
      {
        const comp = [], map = [];
        for (let i = 0; i < up.length; i++) { const ch = up[i]; if (/[A-Z0-9]/.test(ch)) { comp.push(ch); map.push(i); } else if (!/[\s\-.]/.test(ch)) { comp.push('|'); map.push(i); } }
        const cs = comp.join(''), sre = /(?=([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]))/g;
        let sm;
        while ((sm = sre.exec(cs))) {
          const g = sm[1]; sre.lastIndex++;
          if (found.some(f => f.g === g && f.line === li) || !G.checkGstin(g).ok) continue;
          found.push({ g, line: li, idx: map[sm.index], repaired: false });
        }
      }
      if (ocr) {
        const toks = up.replace(/[^A-Z0-9 ]/g, ' ').split(/\s+/);
        // Phase 21: OCR added one character (16 instead of 15): keep it only if dropping exactly one character gives a valid GSTIN
        for (const t of toks) if (t.length === 16) {
          const ok = [...new Set([...Array(16).keys()].map(i => repairGstin(t.slice(0, i) + t.slice(i + 1))).filter(g => g && G.checkGstin(g).ok))];
          if (ok.length === 1 && !found.some(f => f.g === ok[0] && f.line === li)) found.push({ g: ok[0], line: li, idx: up.indexOf(t), repaired: true });
        }
        for (const t of toks) {
          if (t.length === 15 && !found.some(f => f.g === t && f.line === li)) {
            const r = repairGstin(t);
            if (r && G.checkGstin(r).ok) found.push({ g: r, line: li, idx: up.indexOf(t), repaired: r !== t });
          }
        }
      }
    });
    return found;
  }

  let BUYER_KW = /(?<!\bfor\s{0,3})\bm\/s\b|\bmessrs\b|^\s*to\s*,|\b(bill(ed|ing)?\s*to|buyer|recipient|receiver|customer|consignee|ship(ped|ping)?\s*to|sold\s*to|deliver(y|ed)?\s*to|party\s*(name|details)?|details\s*of\s*(receiver|recipient|buyer|consignee)|invoice\s*to|invoiced\s*to|name\s*of\s*(the\s*)?(buyer|recipient|customer|party|receiver))\b/i;
  let SELLER_KW = /\b(seller|supplier|sold\s*by|bill(ed)?\s*from|details\s*of\s*supplier|our\s*gstin|company'?s?\s*gstin|from\s*:)/i;
  // A heading that starts the buyer's part of the invoice
  let BUYER_SECTION_RE = /\b(bill(ed|ing)?\s*to|buyer|consignee|ship(ped|ping)?\s*to|deliver(y|ed)?\s*to|sold\s*to|recipient|receiver|details\s*of\s*(receiver|recipient|buyer|consignee)|invoice\s*to|invoiced\s*to|party\s*details|customer\s*(name|details)|name\s*of\s*(the\s*)?(buyer|recipient|customer|receiver))\b/i;
  const CIN_RE = /\bCIN\b|\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b/i;
  const sectionLabel = m => {
    const w = m.toLowerCase();
    if (/bill/.test(w)) return '"Billing To" section';
    if (/ship|deliver/.test(w)) return '"Shipping To" section';
    if (/consignee/.test(w)) return '"Consignee" section';
    if (/buyer/.test(w)) return '"Buyer" section';
    return '"' + m.trim() + '" section';
  };
  const BASE_BUYER_ONLY = /\b(bill(ed|ing)?\s*to|buyer|sold\s*to|customer|details\s*of\s*(receiver|recipient|buyer))\b/i;
  function firstBuyerSection(lines) { return lines.findIndex(l => BUYER_SECTION_RE.test(l)); }

  // ---------------------------------------------------------------- label dictionary
  // Different words used on Indian invoices for the same field. The built-in reading rules
  // already know most of these; the dictionary is used as an extra search, so adding a label
  // (on the Formats page) can only help.
  const DEFAULT_LABELS = {
    invoiceNo: ['Invoice No', 'Inv No', 'Bill No', 'Invoice #', 'Invoice Number', 'Document No', 'Tax Invoice No', 'Voucher No'],
    invoiceDate: ['Invoice Date', 'Inv Dt', 'Inv Date', 'Bill Date', 'Dated', 'Date of Issue', 'Document Date'],
    taxable: ['Taxable Value', 'Taxable Amt', 'Taxable Amount', 'Assessable Value', 'Sub Total', 'Amount Before Tax', 'Basic Value'],
    total: ['Grand Total', 'Invoice Total', 'Total Invoice Value', 'Total Amount', 'Net Amount', 'Amount Payable', 'Net Payable'],
    posCode: ['Place of Supply', 'POS', 'State of Supply', 'State Code'],
    recipient: ['Billing To', 'Bill To', 'Billed To', 'Buyer', 'Customer', 'Sold To', 'Details of Receiver', 'Details of Receiver (Billed To)', 'Recipient', 'Party', 'M/s'],
    consignee: ['Consignee', 'Ship To', 'Shipped To', 'Shipping To', 'Details of Consignee', 'Details of Consignee (Shipped To)', 'Delivery At', 'Deliver To'],
    supplier: ['Seller', 'From', 'Supplier', 'Details of Supplier', 'Sold By', 'Issued By', 'GSTIN of Supplier', 'Our GSTIN']
  };
  const LABEL_FIELDS = { invoiceNo: 'Invoice No', invoiceDate: 'Invoice Date', taxable: 'Taxable Value', total: 'Invoice Total', posCode: 'Place of Supply', recipient: 'Buyer headings (Bill To – higher priority)', consignee: 'Consignee headings (Ship To – lower priority, delivery address only)', supplier: 'Supplier (seller headings)' };
  const CONS_WORD = /\b(consignee|ship(ped|ping)?\s*to|deliver(y|ed)?\s*(to|at))\b/i;
  let CONS_KW = CONS_WORD;
  const BASE_KW = { buyer: BUYER_KW, seller: SELLER_KW, section: BUYER_SECTION_RE, cons: CONS_WORD };
  let LBL = {};
  const escRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  function labelSource(list) {
    return list.map(l => String(l).trim()).filter(Boolean).map(l => (/^\w/.test(l) ? '\\b' : '') + escRe(l).replace(/\s+/g, '\\s*') + (/\w$/.test(l) ? '\\b' : '')).join('|');
  }
  /** Use a label dictionary ({field: [labels]}); missing fields fall back to the built-in list. */
  function setLabels(dict) {
    const d = {};
    for (const k of Object.keys(DEFAULT_LABELS)) d[k] = (dict && Array.isArray(dict[k]) && dict[k].length ? dict[k] : DEFAULT_LABELS[k]);
    // older saved lists had Ship To / Consignee among the buyer headings: move them to the consignee list
    const isCons = l => CONS_WORD.test(String(l));
    const moved = d.recipient.filter(isCons);
    if (moved.length) { d.recipient = d.recipient.filter(l => !isCons(l)); d.consignee = [...new Set(d.consignee.concat(moved))]; }
    LBL = {};
    for (const k of Object.keys(d)) {
      // "State Code" next to the supplier's details is the supplier's state, so it is only used inside the buyer's address block
      const list = k === 'posCode' ? d[k].filter(l => !/state\s*code/i.test(l)) : d[k];
      const src = labelSource(list);
      LBL[k] = src ? new RegExp('(?:' + src + ')\\s*[:\\-.#]?\\s*', 'i') : null;
    }
    const extra = (k, base) => { const s = labelSource(d[k]); return s ? new RegExp('(?:' + base.source + ')|(?:' + s + ')', 'i') : base; };
    BUYER_KW = extra('recipient', BASE_KW.buyer);
    CONS_KW = extra('consignee', BASE_KW.cons);
    BUYER_KW = new RegExp('(?:' + BUYER_KW.source + ')|(?:' + CONS_KW.source + ')', 'i');
    BUYER_SECTION_RE = extra('recipient', BASE_KW.section);
    SELLER_KW = extra('supplier', BASE_KW.seller);
    return d;
  }

  /** True when no GSTIN is printed above the buyer section (the letterhead may be a picture). */
  function needsHeaderOcr(lines0) {
    const lines = (lines0 || []).map(maskCopy);
    const re = new RegExp(G.GSTIN_FIND_RE.source, 'g');
    const sec = firstBuyerSection(lines);
    const hits = [];
    lines.forEach((L, i) => { re.lastIndex = 0; if (re.test(L.toUpperCase())) hits.push(i); });
    // Phase 19: a GSTIN printed with spaces ("27 ABCDE 1234 F1Z5") counts too
    const fg = findGstins(lines, false);
    for (const o of fg) if (!hits.includes(o.line)) hits.push(o.line);
    if (!hits.length) return true;
    // Phase 21: two different GSTINs already in the text (seller and buyer side by side): nothing to read from a picture
    if (new Set(fg.map(o => o.g)).size >= 2) return false;
    if (sec < 0) return hits.length < 2;
    return !hits.some(i => i < sec);
  }

  /** Decide if a GSTIN belongs to the seller or the buyer. Returns {role, why}. */
  /**
   * Phase 21: seller / buyer by COLUMN. When seller and buyer blocks stand side by side, look only at the
   * headings above the GSTIN in its own column (page positions), e.g. "Sold By" | "Billed To".
   */
  function ownSegOf(layout, occ) {
    const segs = layout && layout[occ.line] && layout[occ.line].segs || [];
    const flat = sg => String(sg.t || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    return segs.find(sg => flat(sg).includes(occ.g)) || segs.find(sg => flat(sg).includes(occ.g.slice(0, 10))) || segs.find(sg => flat(sg).includes(occ.g.slice(5, 15))) || null;
  }
  function gstinRoleByColumn(lines, layout, occ) {
    if (!layout || layout.length !== lines.length || !layout[occ.line] || !(layout[occ.line].segs || []).length) return null;
    const segs0 = layout[occ.line].segs;
    if (segs0.length < 2) return null;   // not a two-column line
    const g = occ.g;
    const own = ownSegOf(layout, occ);
    if (!own) return null;
    const x0 = own.x0, x1 = own.x1;
    const before = String(own.t || '').slice(0, Math.max(0, String(own.t || '').toUpperCase().replace(/\s+/g, ' ').indexOf(g.slice(0, 4))));
    const test = (txt) => {
      const bm = BUYER_KW.exec(txt), sl = SELLER_KW.test(txt);
      if (bm && !sl) return CONS_KW.test(bm[0]) && !BASE_BUYER_ONLY.test(txt) ? { role: 'consignee', why: 'in the ' + sectionLabel(bm[0]) + ' (same column)' } : { role: 'buyer', why: 'in the ' + sectionLabel(bm[0]) + ' (same column)' };
      if (sl && !bm) return { role: 'seller', why: 'under "Seller" / "Sold By" (same column)' };
      return null;
    };
    const r0 = test(before); if (r0) return r0;
    for (let k = 1; k <= 8 && occ.line - k >= 0; k++) {
      const segs = (layout[occ.line - k] || {}).segs || [];
      // the text of this column on the line above: segments that overlap the GSTIN's column
      const col = segs.filter(sg => sg.x0 < x1 + 0.01 && sg.x1 > x0 - 0.01 && Math.abs(sg.x0 - x0) < 0.25).map(sg => sg.t).join(' ');
      if (!col) continue;
      const r = test(col); if (r) return r;
    }
    return null;
  }
  function gstinRole(lines, occ, firstSec, layout) {
    const byCol = gstinRoleByColumn(lines, layout, occ);
    if (byCol) return byCol;
    const L0 = lines[occ.line];
    const segIdx = (() => {
      const segs = segments(L0);
      let pos = 0;
      for (let s = 0; s < segs.length; s++) {
        const at = L0.indexOf(segs[s], pos);
        if (occ.idx >= at && occ.idx < at + segs[s].length) return s;
        pos = at + segs[s].length;
      }
      return 0;
    })();
    const above = firstSec < 0 ? occ.line < 6 : occ.line < firstSec;
    if (above && !BUYER_KW.test(L0.slice(0, occ.idx))) {
      const near = [lines[occ.line - 1], L0, lines[occ.line + 1]].some(l => l && CIN_RE.test(l));
      return { role: 'seller', why: near ? 'next to the CIN in the page header' : 'in the page header' };
    }
    for (let k = 0; k <= 8 && occ.line - k >= 0; k++) {
      const L = lines[occ.line - k];
      const segs = segments(L);
      const txt = k === 0 ? L.slice(0, occ.idx) : (segs.length > 1 && segs[segIdx] ? segs[segIdx] : L);
      const bm = BUYER_KW.exec(txt), s = SELLER_KW.test(txt);
      if (bm && !s) return CONS_KW.test(bm[0]) && !BASE_BUYER_ONLY.test(txt) ? { role: 'consignee', why: 'in the ' + sectionLabel(bm[0]) } : { role: 'buyer', why: 'in the ' + sectionLabel(bm[0]) };
      if (s && !bm) return { role: 'seller', why: 'next to the word "Supplier" / "Seller"' };
    }
    return { role: '', why: '' };
  }

  /** The lines of one address block (e.g. "Billing To"), taking only its own column. */
  function sectionBlock(lines, re) {
    for (let i = 0; i < lines.length; i++) {
      const segs = segments(lines[i]);
      const si = segs.findIndex(s => re.test(s));
      if (si < 0) continue;
      const out = [];
      const rest = segs[si].replace(re, '').replace(/^[\s:\-]+/, '');
      if (rest) out.push(rest);
      for (let k = 1; k <= 8 && i + k < lines.length; k++) {
        const L = lines[i + k];
        if (/\b(hsn|sac|sr\.?\s*no|s\.?\s*no\.?|description|particulars|discrpition)\b/i.test(L)) break;
        const ns = segments(L);
        out.push(segs.length > 1 ? (ns.length >= segs.length ? ns[si] : (si === 0 ? ns[0] : ns[ns.length - 1])) || '' : L);
      }
      return out;
    }
    return null;
  }
  /** A state written in an address block: "State Code : 23", "State : Gujarat" or a state name. */
  function addressState(block) {
    if (!block) return '';
    const text = block.join(' \n ');
    const m = /state\s*code\s*[:\-.]?\s*(\d{2})\b/i.exec(text);
    if (m && G.STATES[m[1]]) return m[1];
    const low = text.toLowerCase();
    let best = '', bestLen = 0;
    for (const [code, name] of Object.entries(G.STATES)) {
      const n = name.toLowerCase().replace(' (old)', '');
      if (n.length > bestLen && new RegExp('\\b' + n.replace(/[.*+?^${}()|[\]\\&]/g, '\\$&') + '\\b').test(low)) { best = code; bestLen = n.length; }
    }
    return best || G.stateCodeByName(low.replace(/[^a-z ]/g, ' ').replace(/\s+/g, ' ') + ' ');
  }
  /** "For ABC PRIVATE LIMITED" above the signature = the supplier. */
  const CO_SUFFIX = /\b(ltd|limited|llp|pvt|private|co|company|enterprises?|traders?|trading|industries|industry|corporation|associates|agency|agencies|services|solutions|& sons|sons|brothers|bros|exports?|imports?|works|stores?|mart|centre|center|electricals?|electronics|hardware|steels?|plastics?|paints?|chemicals?|stationers?|stationery|packaging|pipes?|textiles?|motors|engineering|engineers|automobiles|pharma|medicals?|suppliers?|distributors?|dealers?|marketing)\b\.?/i;
  function signatoryName(lines) {
    for (let i = lines.length - 1; i >= 0; i--) {
      for (const seg of segments(lines[i])) {
        const m = /^\s*for\s*[,:\-]?\s+(.{3,80}?)\s*$/i.exec(seg);
        if (!m) continue;
        const n = m[1].replace(/[.,:\-\s]+$/, '');
        if (n.split(/\s+/).length >= 2 && (CO_SUFFIX.test(n) || (n === n.toUpperCase() && /[A-Z]{3}/.test(n)))) return n;
      }
    }
    return '';
  }
  const TITLE_RE = /^(tax\s*invoice|invoice|bill\s*of\s*supply|credit\s*note|debit\s*note|original|duplicate|triplicate|e-?invoice|gst\s*invoice|retail\s*invoice|proforma)/i;
  function cleanName(s) {
    if (!s) return '';
    s = s.replace(/^('?s\s*)?(name|m\s*\/\s*s\.?|ms\.?|messrs\.?|party\s*name)\s*[:\-.]?\s*/i, '').replace(/^[:\-.\s]+/, '').replace(/^(m\s*\/\s*s\.?|messrs\.?)\s+/i, '').trim();
    s = segments(s)[0].trim();
    s = s.replace(/\s*\b(gstin|gst\s*no|state|address|pan)\b.*$/i, '').trim();   // whole words: "Wagle Estate" stays
    s = s.replace(/^(sold\s*by|sold|seller|supplier|billed\s*from|from)\b\s*[:\-.]?\s*/i, '').trim();
    if (s.length < 3 || !/[A-Za-z]{2}/.test(s) || /^\d/.test(s)) return '';
    // Phase 24: a PAN, a GSTIN or a heading such as "Invoice No. & Date." is never a name
    if (/^[A-Z]{5}\d{4}[A-Z]$/i.test(s.replace(/\s/g, '')) || /\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]{3}/i.test(s.replace(/\s/g, ''))) return '';
    if (/\b(invoice|inv)\s*(no|number|#|date)\b|\b(no\.?\s*&\s*date|date\s*&\s*no|e-?way|irn|ack\.?\s*no|place\s*of\s*supply|due\s*date|order\s*no|challan\s*no|state\s*code)\b/i.test(s)) return '';
    if ((s.match(/\d/g) || []).length > s.length / 3) return '';
    // Phase 21: a lone label word is never a name
    if (/^(sold|by|to|from|name|date|dated|bill|billed|buyer|seller|supplier|party|customer|details|address|consignee|recipient|invoice|no|m\/s)[.:]?$/i.test(s)) return '';
    return s.slice(0, 90);
  }
  function nameAfterLabel(lines, labelRe, layout) {
    for (let i = 0; i < lines.length; i++) {
      const L = lines[i];
      const segs = segments(L);
      for (let s = 0; s < segs.length; s++) {
        const m = labelRe.exec(segs[s]);
        if (!m) continue;
        const rest = cleanName(segs[s].slice(m.index + m[0].length));
        if (rest) return rest;
        // "Party Name      : ABC Ltd" – the value is in the next column of the same line
        // ("Recipient:   ABC Ltd" is fine; a far-away column is another block, e.g. the seller's name on the right)
        if (segs[s + 1]) {
          const ls = layout && layout[i] && layout[i].segs && layout[i].segs.length === segs.length ? layout[i].segs : null;
          const near = ls ? ls[s + 1].x0 - ls[s].x1 < 0.1 : false;
          const labelOnly = segs[s].trim().length <= m[0].trim().length + 1;   // the segment is just the label ("Sold" … "By:" split by OCR)
          if (/^\s*[:\-]/.test(segs[s + 1]) || ((/[:\-]\s*$/.test(segs[s]) || labelOnly) && near && !/:/.test(segs[s + 1]))) { const nx = cleanName(segs[s + 1]); if (nx) return nx; }
        }
        for (let k = 1; k <= 2 && i + k < lines.length; k++) {
          const nsegs = segments(lines[i + k]);
          const cand = cleanName(nsegs.length > s ? nsegs[s] : nsegs[0]);
          if (cand && !/gstin|address|state|place/i.test(cand)) return cand;
        }
      }
    }
    return '';
  }
  /**
   * Phase 21: the party's name is usually the first line of its block, just above its GSTIN, in the same column.
   * occ = {line, g}. Address lines (numbers, road, city with comma …) are skipped.
   */
  const ADDR_RE = /\d|,|\b(road|rd|street|st|nagar|floor|plot|shop|near|opp|estate|midc|area|lane|marg|sector|dist|district|taluka|tal|pin|pincode|india|state|address|phone|mob|email|gstin|pan|cin|tel|fax|www)\b/i;
  function nameAboveGstin(lines, layout, occ) {
    if (!occ || occ.line === undefined) return '';
    const own = ownSegOf(layout, occ);
    for (let k = 1; k <= 5 && occ.line - k >= 0; k++) {
      const i = occ.line - k;
      let txt = '';
      if (own && layout[i] && layout[i].segs) txt = layout[i].segs.filter(sg => sg.x0 < own.x1 + 0.01 && sg.x1 > own.x0 - 0.01 && Math.abs(sg.x0 - own.x0) < 0.12).map(sg => sg.t).join(' ');
      else txt = segments(lines[i])[0] || '';
      txt = String(txt || '').trim();
      if (!txt) continue;
      if (BUYER_SECTION_RE.test(txt) || SELLER_KW.test(txt) || TITLE_RE.test(txt) || /\b(invoice|bill|date|dated)\b/i.test(txt)) break;   // reached the heading of the block
      const n = cleanName(txt);
      if (!n) continue;
      if (CO_SUFFIX.test(n) || (!ADDR_RE.test(n) && n.split(/\s+/).length >= 2 && n.split(/\s+/).length <= 8)) return n;
    }
    return '';
  }
  function letterheadName(lines) {
    for (let i = 0; i < Math.min(lines.length, 8); i++) {
      const seg = segments(lines[i])[0].trim();
      // Phase 21: whole words only ("PACKAGING" is not "ack"); a buyer heading ends the letterhead
      if (seg && (BUYER_SECTION_RE.test(seg) || /^\s*(to\s*,|m\s*\/\s*s\b|messrs\b)/i.test(seg))) break;
      if (seg && ADDR_RE.test(seg) && !CO_SUFFIX.test(seg)) continue;   // an address line, not the name
      if (!seg || TITLE_RE.test(seg) || /:/.test(seg) || /\b(gstin|invoice|irn|ack|page|phone|ph|mob|mobile|email|e-?mail|challan|order|date|dated|state\s*code|pan|cin)\b|@|www\./i.test(seg)) continue;
      const n = cleanName(seg);
      if (n && n.split(/\s+/).length <= 10) return n;
    }
    return '';
  }

  // ---------------------------------------------------------------- items
  const UNIT_RE = /^(nos?|pcs?|pieces?|kgs?|kilograms?|gms?|grams?|mtrs?|meters?|metres?|ltrs?|litres?|liters?|box(es)?|sets?|hrs?|hours?|units?|pairs?|doz(en)?|bags?|rolls?|sqft|sq\.?ft|sqm|cft|tons?|mt|qtl|each|ea|job|lot|months?|days?|bottles?|packs?|pkts?|cartons?|ctns?|nos\.)$/i;
  function parseItems(lines) {
    const hdr = lines.findIndex(l => /\b(hsn|sac)\b/i.test(l) && /(qty|quantity|rate|amount|value|price)/i.test(l));
    if (hdr < 0) return [];
    const items = [];
    for (let i = hdr + 1; i < lines.length; i++) {
      const L = lines[i].trim();
      if (/^(sub\s*-?\s*total|total\b|taxable\s*value|amount\s*in\s*words|in\s*words|basic\s*val|cgst|sgst|igst|grand|round|less|add|bank|declaration|terms)/i.test(L)) break;
      const toks = L.split(/\s+/);
      let h = -1;
      for (let t = 1; t < toks.length; t++) {
        if (/^(\d{4}|\d{6}|\d{8})$/.test(toks[t]) && toks.slice(0, t).some(x => /[A-Za-z]{2}/.test(x))) {
          // "NOVEMBER 2026" is a month and year, not an HSN code
          if (/^(19|20)\d\d$/.test(toks[t]) && /^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[.,\-]?$/i.test(toks[t - 1])) continue;
          h = t; break;
        }
      }
      if (h < 0) {
        // description continuation line
        if (items.length && /[A-Za-z]{3}/.test(L) && !moneyTokens(L).length) items[items.length - 1].description += ' ' + L.replace(/\s{2,}/g, ' ');
        continue;
      }
      let desc = toks.slice(0, h).join(' ').replace(/^\d{1,3}[.)]?\s+/, '').replace(/\s{2,}/g, ' ').trim();
      const tail = toks.slice(h + 1);
      let gstRate = null, unit = '';
      const nums = [];
      for (const t of tail) {
        if (/^\d+(\.\d+)?%$/.test(t)) { if (gstRate === null) gstRate = G.snapRate(parseFloat(t)); continue; }
        if (UNIT_RE.test(t.replace(/[.,]$/, ''))) { if (!unit) unit = t.replace(/[.,]$/, ''); continue; }
        const v = G.num(t);
        if (v !== null) nums.push(v);
      }
      const it = { description: desc, hsn: toks[h], qty: null, unit, rate: null, discount: 0, taxable: null, gstRate };
      if (nums.length >= 3) {
        it.qty = nums[0]; it.rate = nums[1];
        const gross = G.round2(it.qty * it.rate);
        const rest = nums.slice(2);
        let idx = rest.findIndex(v => Math.abs(v - gross) <= 1);
        if (idx >= 0) it.taxable = rest[idx];
        else {
          // maybe a discount column: gross - d = t
          for (let a = 0; a < rest.length && it.taxable === null; a++)
            for (let b = a + 1; b < rest.length; b++)
              if (Math.abs(gross - rest[a] - rest[b]) <= 1) { it.discount = rest[a]; it.taxable = rest[b]; break; }
          if (it.taxable === null) {
            const below = rest.filter(v => v <= gross + 1);
            it.taxable = below.length ? below[below.length - 1] : rest[rest.length - 1];
            if (it.taxable < gross) it.discount = G.round2(gross - it.taxable);
          }
        }
        // a rate column written without "%" (e.g. 18) right after taxable
        if (it.gstRate === null) {
          const after = rest.slice(rest.indexOf(it.taxable) + 1);
          const r = after.find(v => G.ALL_RATES.includes(v) && v > 0);
          if (r !== undefined) it.gstRate = r;
        }
      } else if (nums.length === 2) { it.qty = nums[0]; it.taxable = nums[1]; it.rate = it.qty ? G.round2(nums[1] / nums[0]) : null; }
      else if (nums.length === 1) it.taxable = nums[0];
      items.push(it);
    }
    return items;
  }

  // ---------------------------------------------------------------- taxes
  const TAX_LABELS = [
    { k: 'cgst', re: /\b(c\.?\s?gst|central\s*(gst|tax))\b/ig },
    { k: 'sgst', re: /\b(s\.?\s?gst|ut\.?\s?gst|state\s*(gst|tax)|state\s*\/\s*ut\s*tax)\b/ig },
    { k: 'igst', re: /\b(i\.?\s?gst|integrated\s*(gst|tax))\b/ig },
    { k: 'cess', re: /\b(comp(ensation)?\.?\s*)?cess\b/ig }
  ];
  function parseTaxLines(lines) {
    const out = { cgst: [], sgst: [], igst: [], cess: [] };
    const seen = new Set();
    for (const L of lines) {
      if (/gstin|total\s*tax|tax\s*amount\s*\(in\s*words|in\s*words/i.test(L) && !/\d+\.\d{2}/.test(L)) continue;
      if (/\b(hsn|sac)\b/i.test(L) && /(qty|quantity|rate)/i.test(L)) continue; // table header
      const hits = [];
      for (const t of TAX_LABELS) {
        t.re.lastIndex = 0; let m;
        while ((m = t.re.exec(L))) hits.push({ k: t.k, i: m.index, end: m.index + m[0].length });
      }
      if (!hits.length) continue;
      hits.sort((a, b) => a.i - b.i);
      // a header row like "CGST  SGST  IGST" with no amounts
      for (let h = 0; h < hits.length; h++) {
        const seg = L.slice(hits[h].end, h + 1 < hits.length ? hits[h + 1].i : L.length);
        const rm = /(\d+(?:\.\d+)?)\s*%/.exec(seg);
        const amt = lastMoney(seg.replace(/(\d+(?:\.\d+)?)\s*%/g, ' '));
        if (amt === null) continue;
        const rate = rm ? parseFloat(rm[1]) : null;
        const key = hits[h].k + '|' + rate + '|' + amt;
        if (seen.has(key)) continue;
        seen.add(key);
        out[hits[h].k].push({ rate, amt });
      }
    }
    return out;
  }

  function firstMatchAmount(lines, patterns, exclude) {
    for (const re of patterns) {
      const cands = [];
      for (const L of lines) {
        const m = re.exec(L);
        if (!m) continue;
        if (exclude && exclude.test(L)) continue;
        const v = lastMoney(L.slice(m.index + m[0].length));
        if (v !== null) cands.push(v);
      }
      if (cands.length) return Math.max(...cands);
    }
    return null;
  }

  // ---------------------------------------------------------------- amount in words (Phase 7)
  const W_SMALL = { zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20, thirty: 30, forty: 40, fourty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 };
  const W_BIG = { thousand: 1e3, lakh: 1e5, lakhs: 1e5, lac: 1e5, lacs: 1e5, crore: 1e7, crores: 1e7, million: 1e6 };
  const W_FILL = new Set(['rupees', 'rupee', 'inr', 'rs', 'only', 'and', 'indian', 'amount', 'chargeable', 'in', 'words', 'total', 'invoice', 'value', 'the', 'of', 'grand', 'net', 'payable']);
  /** "One Lakh Eighteen Thousand and Fifty Paise" -> 118000.5. Returns null when unsure. */
  function wordsToNumber(str) {
    const tk = str.toLowerCase().replace(/[^a-z\s]/g, ' ').split(/\s+/).filter(Boolean);
    const num = arr => {
      let total = 0, cur = 0, seen = false;
      for (const w of arr) {
        if (w in W_SMALL) { cur += W_SMALL[w]; seen = true; }
        else if (w === 'hundred') { cur = (cur || 1) * 100; seen = true; }
        else if (w in W_BIG) { total += (cur || 1) * W_BIG[w]; cur = 0; seen = true; }
        else if (!W_FILL.has(w)) return null;   // an unknown word: probably misread, do not guess
      }
      return seen ? total + cur : null;
    };
    const pi = tk.findIndex(w => w === 'paise' || w === 'paisa');
    if (pi < 0) return num(tk);
    let rup, pai;
    const after = tk.slice(pi + 1).filter(w => w in W_SMALL);
    if (after.length) { rup = tk.slice(0, pi); pai = tk.slice(pi + 1); }
    else { const a = tk.lastIndexOf('and', pi); rup = a >= 0 ? tk.slice(0, a) : []; pai = tk.slice(a + 1, pi); }
    const r = rup.length ? num(rup) : 0, q = num(pai);
    if (r === null || q === null || q > 99) return null;
    return G.round2(r + q / 100);
  }
  /** The invoice total written in words ("Amount Chargeable (in words): INR ... Only"), or null. */
  function amountInWords(lines) {
    for (let i = 0; i < lines.length; i++) {
      const L = lines[i];
      if (/tax\s*amount|tax\s*\(in\s*words|gst\s*amount/i.test(L)) continue;
      if (!/in\s*words|\b(rupees|inr)\b.*\bonly\b/i.test(L)) continue;
      let t = L.replace(/^.*?(in\s*words\)?\s*[:\-]?|\brupees\b|\binr\b)/i, ' ');
      if (!/\bonly\b/i.test(t) && lines[i + 1] && /\bonly\b/i.test(lines[i + 1])) t += ' ' + lines[i + 1];
      t = t.replace(/\bonly\b.*$/i, '');
      if (!/[a-z]{3,}/i.test(t)) continue;
      const v = wordsToNumber(t);
      if (v !== null && v > 0) return v;
    }
    return null;
  }

  // ---------------------------------------------------------------- confidence % for each field (Phase 7)
  const PCT_FIELDS = ['supplierName', 'supplierGstin', 'recipientName', 'recipientGstin', 'invoiceNo', 'invoiceDate', 'taxable', 'cgst', 'sgst', 'igst', 'total', 'hsn'];
  const QR_KEY = { supplierGstin: 'SellerGstin', recipientGstin: 'BuyerGstin', invoiceNo: 'DocNo', invoiceDate: 'DocDt', total: 'TotInvVal' };
  /** 100 = read exactly (PDF text or e-invoice QR); for OCR, the reading engine's own certainty for
   *  the line where the value was found, limited by the tool's checks. A passed cross-check
   *  (valid GSTIN check digit, amounts adding up) keeps it at 90 or more. */
  function fieldPct(read, f, conf) {
    const L = [].concat(read.layout || [], read.headerLayout || []).map(m => ({ t: (m.segs || []).map(x => x.t).join(' '), c: m.c, p: m.p || 1, y: m.y, segs: m.segs || [] }));
    const norm = v => String(v).toUpperCase().replace(/[\s,₹]/g, '');
    const find = v => { const n = norm(v); if (n.length < 3) return null; return L.find(l => norm(l.t).includes(n)) || null; };
    const docOcr = read.ocrConf !== null && read.ocrConf !== undefined;
    const CAP = { High: 100, Medium: 90, Low: 65 };
    const out = {}, where = {};
    const place = (hit, v) => {
      if (!hit || !hit.y) return null;
      const n = norm(v), sg = hit.segs.find(x => norm(x.t).includes(n));
      const xs = sg ? [sg.x0, sg.x1] : [Math.min(...hit.segs.map(x => x.x0)), Math.max(...hit.segs.map(x => x.x1))];
      return { p: hit.p, y: +hit.y.toFixed(4), x0: +(xs[0] || 0).toFixed(4), x1: +(xs[1] || 0).toFixed(4) };
    };
    for (const k of PCT_FIELDS) {
      const v = k === 'hsn' ? (f.hsnList || [])[0] : f[k];
      const lvl = conf[k] || 'Low';
      if (v === null || v === undefined || v === '') { out[k] = lvl === 'Low' ? 0 : CAP[lvl]; continue; }
      if (read.qr && QR_KEY[k] && read.qr[QR_KEY[k]] && lvl === 'High') { out[k] = 100; continue; }
      let hit = null;
      if (typeof v === 'number') { if (v !== 0) hit = find(v.toFixed(2)) || find(G.inr(v)) || find(String(Math.round(v))); }
      else if (k !== 'invoiceDate') hit = find(v);
      else { const [y, m, d] = String(v).split('-'); hit = find(d + '-' + m + '-' + y) || find(d + '/' + m + '/' + y) || find(d + '.' + m + '.' + y); }
      const w = hit && place(hit, typeof v === 'number' ? (find(v.toFixed(2)) ? v.toFixed(2) : G.inr(v)) : k === 'invoiceDate' ? hit.t : v);
      if (w) where[k] = w;
      const lc = hit ? (typeof hit.c === 'number' ? hit.c : null) : (docOcr && (typeof v !== 'number' || v !== 0) ? read.ocrConf : null);
      let pct = lc === null ? CAP[lvl] : Math.min(lvl === 'High' ? 99 : CAP[lvl], Math.round(lc));
      if (lc !== null && lvl === 'High' && pct < 90) pct = 90;
      out[k] = Math.max(0, pct);
    }
    return { pct: out, where };
  }
  /** Handwritten (fully or partly)? A best guess from the OCR results, without a handwriting model:
   *  (a) many uncertain words and wavy lines, or (b) a printed form where the filled-in values read badly. */
  function looksHandwritten(read, pct, f) {
    if (!read.hw || read.ocrConf === null || read.ocrConf === undefined) return null;
    // Without a handwriting model a very poor print scan looks the same: such scans are flagged too (safer: a person checks every field)
    if (read.hw.lowShare >= 0.2 && read.hw.dev >= 0.1) return 'many words are irregular and hard to read: handwriting, or a very poor scan';
    const has = k => f && f[k] !== null && f[k] !== undefined && f[k] !== '' && f[k] !== 0;   // a value was read (not simply missing)
    const weak = ['invoiceNo', 'invoiceDate', 'total', 'supplierName'].filter(k => has(k) && pct[k] !== undefined && pct[k] < 70);
    if (weak.length >= 2 && read.ocrConf >= 65) return 'the printed parts read well, but the filled-in values (' + weak.length + ' key fields) read badly, as on a hand-filled bill book';
    // neither the invoice number nor the date could be read, and the reading quality is not good: usually handwriting
    const addsUp = f && has('total') && has('taxable') && Math.abs(f.taxable + (f.cgst || 0) + (f.sgst || 0) + (f.igst || 0) + (f.cess || 0) + (f.roundOff || 0) - f.total) <= 1
      && (pct.total === undefined || pct.total >= 80);
    if (!has('invoiceNo') && !has('invoiceDate') && read.ocrConf < 85 && !(addsUp && read.ocrConf >= 75)) return 'the invoice number and date could not be read and the reading quality is low (' + Math.round(read.ocrConf) + '%): handwriting, or a very poor scan';
    return null;
  }

  // ---------------------------------------------------------------- main parser
  /**
   * Turn text lines (+ optional QR data) into an invoice record.
   * client: {gstin, ...}; mappingParties: {GSTIN: ledgerName}
   */
  // ---------------------------------------------------------------- Phase 22: MSME (Udyam) details
  const MSME_LABEL = /\b(udyam|msme|m\.s\.m\.e|udyog\s*aadh?aa?r|uam|uan|micro\s*,?\s*small|ssi\s*reg|nsic|em-?ii)\b/i;
  /**
   * The supplier's MSME registration: Udyam number (UDYAM-XX-00-0000000), or an old Udyog Aadhaar / other
   * number printed after an MSME label, plus the category (Micro / Small / Medium) and activity.
   * A number printed in the buyer's block, or the client's own number on a sale, is not the supplier's.
   */
  function findMsme(lines, occ, sup, rec, client) {
    const out = { udyam: '', cat: '', act: '', note: '' };
    if (client && client.gstin && sup && sup === client.gstin) return out;   // a sale: the number printed is the client's own
    let at = -1;
    for (let i = 0; i < lines.length && !out.udyam; i++) {
      // the number may run over two lines ("UDYAM-MH-26-" / "0012345")
      const u = G.normUdyam(lines[i]) || (/U\s*D\s*Y\s*A\s*M/i.test(lines[i]) ? G.normUdyam(lines[i] + ' ' + (lines[i + 1] || '')) : '');
      if (u) { out.udyam = u; at = i; }
    }
    if (!out.udyam) {
      for (let i = 0; i < lines.length && !out.udyam; i++) {
        if (!MSME_LABEL.test(lines[i])) continue;
        const L = lines[i] + ' ' + (lines[i + 1] || '');
        // "Udyam Reg. No.: MH-26-0012345" (without the word UDYAM in the number)
        let m = /\b(udyam)\b[^:\n]{0,30}[:\-]\s*([A-Z]{2})\s*-\s*(\d{2})\s*-\s*(\d{7})\b/i.exec(L);
        if (m) { out.udyam = 'UDYAM-' + m[2].toUpperCase() + '-' + m[3] + '-' + m[4]; at = i; break; }
        // old Udyog Aadhaar (UAM): MH26A0012345
        m = /\b([A-Z]{2}\s?\d{2}\s?[A-Z]\s?\d{7})\b/.exec(L.replace(/udyog\s*aadh?aa?r/ig, ' '));
        if (m && /udyog|uam|uan|aadh?aa?r|msme/i.test(L)) { out.udyam = m[1].replace(/\s/g, '').toUpperCase(); at = i; break; }
        // any other number after an MSME label ("MSME Reg No : 27-022-12-01234")
        m = /\b(?:msme|m\.s\.m\.e|ssi|nsic|em-?ii)\b[^:\n]{0,30}?(?:no|number|reg(?:istration)?)\.?\s*[:\-]\s*([A-Z0-9][A-Z0-9\-\/ ]{5,24}[A-Z0-9])/i.exec(lines[i]);
        if (m && /\d{4}/.test(m[1]) && !G.checkGstin(m[1].replace(/\s/g, '').toUpperCase()).ok) { out.udyam = m[1].trim().toUpperCase(); at = i; break; }
      }
    }
    if (!out.udyam) return out;
    // the client's own number (e.g. printed in the buyer's block of a purchase bill) is not the supplier's
    const own = client && client.udyamNo ? String(client.udyamNo).toUpperCase() : '';
    const near = g => { const ls = (occ || []).filter(o => o.g === g).map(o => Math.abs(o.line - at)); return ls.length ? Math.min(...ls) : 99; };
    if ((own && out.udyam === own) || (rec && rec !== sup && near(rec) <= 3 && near(rec) < near(sup))) {
      out.note = 'MSME number ' + out.udyam + ' is printed in the buyer\'s part of the invoice, so it was not taken as the supplier\'s.';
      out.udyam = '';
      return out;
    }
    // category and activity: on the same line, the lines around it, or after an MSME label anywhere
    const win = lines.slice(Math.max(0, at - 2), at + 4).join(' ');
    const all = lines.filter(l => MSME_LABEL.test(l) || /\b(enterprise|category|type\s*of\s*(enterprise|unit)|major\s*activity)\b/i.test(l)).join(' ');
    const CAT = '(micro|small|medium)', ACT = '(manufactur\\w*|services?|trad(?:ing|ers?)|retail\\s*trad\\w*|wholesale\\s*trad\\w*)';
    const catRes = [new RegExp('\\b' + CAT + '\\s*(?:enterprise|unit|industry|scale|category)\\b', 'i'),
      new RegExp('\\b(?:category|class(?:ification)?|type\\s*of\\s*(?:enterprise|unit)|enterprise\\s*type|enterprise)\\s*[:\\-]?\\s*' + CAT + '\\b', 'i'),
      new RegExp('\\b(?:msme|udyam)\\b[^:\\n]{0,40}?[:\\-(\\[]\\s*' + CAT + '\\b', 'i'), new RegExp('\\(\\s*' + CAT + '\\s*\\)', 'i')];
    const actRes = [new RegExp('\\b(?:major\\s*activity|activity|nature\\s*of\\s*(?:activity|business|enterprise))\\s*[:\\-]?\\s*' + ACT, 'i'),
      new RegExp('\\b' + ACT + '\\s*(?:enterprise|unit|activity)\\b', 'i'),
      new RegExp('\\b' + CAT + '\\s*(?:enterprise|unit)?\\s*[-–,\\/(|]\\s*' + ACT, 'i')];   // "(Micro Enterprise - Manufacturing)"
    for (const t0 of [win, all]) {
      const t = t0.replace(/micro\s*,\s*small\s*(and|&)\s*medium/ig, ' ').replace(/goods\s*(and|&)\s*services?\s*tax/ig, ' ');
      if (!out.cat) for (const re of catRes) { const c = re.exec(t); if (c) { out.cat = c[1][0].toUpperCase() + c[1].slice(1).toLowerCase(); break; } }
      if (!out.act) for (const re of actRes) { const a = re.exec(t); if (a) { const w = a[a.length - 1]; out.act = /^manuf/i.test(w) ? 'Manufacturing' : /^serv/i.test(w) ? 'Services' : 'Trading'; break; } }
    }
    return out;
  }

  // ---------------------------------------------------------------- Phase 20: several invoices in one PDF
  const MAX_PAGES = 50;
  const INV_HEAD_RE = /\b(tax\s*invoice|invoice|bill\s*of\s*supply|retail\s*invoice|cash\s*memo|credit\s*note|debit\s*note|estimate|bill)\b/i;
  const INV_NO_LBL = /\b(invoice|inv|bill|voucher|document)\s*(no|number|#)\b/i;
  /** Does this page look like the first page of an invoice (heading or invoice-number label near the top)? */
  function looksLikeInvoiceStart(pl) {
    const top = (pl || []).slice(0, 15);
    return top.some(l => INV_HEAD_RE.test(l)) || (pl || []).slice(0, 30).some(l => INV_NO_LBL.test(l));
  }
  /** The part of a reading that belongs to some pages only. Page numbers stay as in the PDF. */
  function subRead(read, pages) {
    const want = new Set(pages);
    const idx = []; (read.layout || []).forEach((m, i) => { if (want.has(m.p)) idx.push(i); });
    const hIdx = []; (read.headerLayout || []).forEach((m, i) => { if (want.has(m.p)) hIdx.push(i); });
    const qp = Object.keys(read.qrByPage || {}).map(Number).filter(p => want.has(p)).sort((a, b) => a - b)[0];
    const pageTypes = pages.map(p => (read.pageTypes || [])[p - 1 - ((read.pageRange && read.pageRange[0] - 1) || 0)]).filter(Boolean);
    const kinds = [...new Set(pageTypes.filter(t => t !== 'Blank'))];
    const notes = (read.notes || []).filter(n => { const m = /\bpage\s+(\d+)\b/i.exec(n); return !m || want.has(+m[1]); });
    return Object.assign({}, read, {
      lines: idx.map(i => read.lines[i]), layout: idx.map(i => read.layout[i]),
      headerLines: hIdx.map(i => read.headerLines[i]), headerLayout: hIdx.map(i => read.headerLayout[i]),
      qr: qp ? read.qrByPage[qp] : null, pages: pages.length, pageTypes, notes,
      source: kinds.length === 1 ? kinds[0] : kinds.length ? 'Mixed' : read.source,
      method: qp ? read.method : read.method.replace(/^QR code \+ /, '')
    });
  }
  const normNo = v => String(v || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  /**
   * Split a PDF reading into invoices. Returns null for one invoice, else [{pages:[..], from, to, no}].
   * A page starts a new invoice when it looks like an invoice start and has another invoice number
   * (or another supplier GSTIN). "Page 2 of 3" pages and copies (same invoice number) stay with their invoice.
   */
  function splitPages(read, client, mappingParties) {
    if (!read || !read.layout || read.layout.length !== read.lines.length) return null;
    const pages = [...new Set(read.layout.map(m => m.p))].sort((a, b) => a - b);
    if (pages.length < 2) return null;
    const sigs = pages.map(p => {
      const sr = subRead(read, [p]);
      const txt = sr.lines.join('\n');
      let f = {};
      try { f = parseInvoice(sr, client, mappingParties).f || {}; } catch (e) { f = {}; }
      const po = /\bpage\s*(\d+)\s*(?:of|\/)\s*(\d+)\b/i.exec(txt);
      const qr = sr.qr;
      return { p, no: normNo(qr && qr.DocNo || f.invoiceNo), rawNo: (qr && qr.DocNo) || f.invoiceNo || '', sg: (qr && qr.SellerGstin) || f.supplierGstin || '', total: f.total,
        start: looksLikeInvoiceStart(sr.lines) || !!qr, cont: po ? +po[1] > 1 : false, empty: !sr.lines.some(l => l && l.trim()) };
    });
    const groups = [];
    let cur = null;
    for (const s of sigs) {
      const valid = g => g && G.checkGstin(g).ok;
      // the same invoice number = the same invoice (a second copy: Original / Duplicate / Triplicate)
      const isNew = !cur || (!s.cont && !s.empty && s.start && !(s.no && s.no === cur.no) && (
        (s.no && cur.no && s.no !== cur.no) ||
        (valid(s.sg) && valid(cur.sg) && s.sg !== cur.sg)));
      if (isNew) { cur = { pages: [s.p], no: s.no, rawNo: s.rawNo, sg: s.sg }; groups.push(cur); }
      else { cur.pages.push(s.p); if (!cur.no && s.no) { cur.no = s.no; cur.rawNo = s.rawNo; } if (!cur.sg && s.sg) cur.sg = s.sg; }
    }
    if (groups.length < 2 || groups.filter(g => g.no).length < 2) return null;
    return groups.map(g => ({ pages: g.pages, from: g.pages[0], to: g.pages[g.pages.length - 1], no: g.rawNo }));
  }

  // "ORIGINAL FOR RECIPIENT" / "DUPLICATE FOR TRANSPORTER" mark the copy, not the buyer's section.
  // Blanked out (same length, so positions stay) before the supplier and buyer are worked out.
  const COPY_MARK = /\b(original|duplicate|triplicate|quadruplicate|extra|office)\s*(copy\s*)?(for|of)\s*(the\s*)?(recipient|buyer|receiver|transporter|supplier|consignee|seller)\b/ig;
  const maskCopy = l => typeof l === 'string' ? l.replace(COPY_MARK, m => ' '.repeat(m.length)) : l;
  function parseInvoice(read0, client, mappingParties) {
    const read = Object.assign({}, read0, { lines: (read0.lines || []).map(maskCopy), headerLines: (read0.headerLines || []).map(maskCopy) });
    const lines = read.lines || [];
    const ocr = /OCR/.test(read.method) && !/PDF text$/.test(read.method) && !/header OCR$/.test(read.method);
    const qr = read.qr;
    const text = lines.join('\n');
    const base = ocr ? 'Medium' : 'High';
    const f = {}, conf = {}, notes = [...(read.notes || [])];
    const set = (k, v, c) => { f[k] = v; conf[k] = v === '' || v === null || v === undefined ? 'Low' : c; };

    // ---- document type
    let docType = 'Tax Invoice';
    const top = lines.slice(0, 15).join(' ');
    if (/credit\s*note/i.test(top) || /\b(?:CN|C\.N\.)\s*(?:No|Number|#)\b/.test(top)) docType = 'Credit Note';
    else if (/debit\s*note/i.test(top) || /\b(?:DN|D\.N\.)\s*(?:No|Number|#)\b/.test(top)) docType = 'Debit Note';
    else if (/bill\s*of\s*supply/i.test(top)) docType = 'Bill of Supply';
    else if (/revised\s*(tax\s*)?invoice/i.test(top)) docType = 'Revised Invoice';
    else if (/export\s*invoice|supply\s*meant\s*for\s*export|export\s*under\s*(bond|lut)/i.test(top)) docType = 'Export Invoice';
    if (qr && qr.DocTyp) docType = { INV: 'Tax Invoice', CRN: 'Credit Note', DBN: 'Debit Note' }[qr.DocTyp] || docType;

    // ---- GSTINs
    // Every 15-character GSTIN; OCR text first has O/0, I/1, S/5, B/8 mix-ups corrected.
    const src = {};
    const firstSec = firstBuyerSection(lines);
    const occ = findGstins(lines, ocr);
    const head = findGstins(read.headerLines || [], true);
    if (occ.some(o => o.repaired) || head.some(o => o.repaired)) notes.push('Some GSTIN characters were corrected after OCR (for example the letter O read as zero). Please check the GSTINs.');
    const uniq = [];
    for (const o of head) if (!uniq.find(u => u.g === o.g)) {
      // Phase 16: "M/s. ABC Ltd  GSTIN ..." / "To, ..." near the top is the buyer, not the letterhead
      const hl = (read.headerLines || [])[o.line] || '';
      // Phase 19: the buyer heading may be on the line just above the GSTIN ("Bill To: …" then "GSTIN: …")
      const above = (read.headerLines || []).slice(Math.max(0, o.line - 2), o.line).reverse().find(l => BUYER_SECTION_RE.test(l) || BUYER_KW.test(l));
      const bm = BUYER_KW.exec(hl.slice(0, o.idx)) || (above && (BUYER_SECTION_RE.exec(above) || BUYER_KW.exec(above)));
      uniq.push(Object.assign(bm ? { role: 'buyer', why: 'after "' + bm[0].trim() + '" near the top of the invoice' } : { role: 'seller', why: 'in the page header (letterhead picture, read by OCR)' }, o));
    }
    for (const o of occ) {
      const r = gstinRole(lines, o, firstSec, read.layout);
      const u = uniq.find(x => x.g === o.g);
      if (!u) uniq.push(Object.assign(r, o));
      else if (!u.role && r.role) Object.assign(u, r);
      // Phase 19: the header picture guess ("seller") gives way when the page text places this GSTIN under a buyer heading
      else if (r.role === 'buyer' && u.role === 'seller' && /page header/.test(u.why || '')) Object.assign(u, r, { g: u.g });
      // Phase 21: a decision by column (side-by-side blocks) is the most reliable one
      else if (r.role && /same column/.test(r.why || '') && u.role !== r.role) Object.assign(u, r, { g: u.g });
    }
    const cg = client && client.gstin ? client.gstin.toUpperCase() : '';
    let sup = '', rec = '', supWhy = '', recWhy = '', supAssumed = false, b2c = false;
    const sellerC = uniq.filter(u => u.role === 'seller'), consC = uniq.filter(u => u.role === 'consignee');
    // "Bill To" (buyer) wins over "Ship To / Consignee"; the consignee is used only when no buyer GSTIN is found
    const buyerC = uniq.filter(u => u.role === 'buyer').concat(consC);
    if (sellerC.length) { sup = sellerC[0].g; supWhy = sellerC[0].why; }
    const bpick = buyerC.find(b => b.g !== sup);
    if (bpick) { rec = bpick.g; recWhy = bpick.why; }
    const others = uniq.filter(u => u.g !== sup && u.g !== rec && !u.role);
    if (!sup && others.length && !(uniq.length === 1)) { const o = others.shift(); sup = o.g; supWhy = 'the first GSTIN on the invoice'; }
    if (!rec && others.length) { const o = others.find(x => x.g !== sup); if (o) { rec = o.g; recWhy = 'the second GSTIN on the invoice'; } }
    let gConf = base;
    if (uniq.length >= 2 && !sellerC.length && !buyerC.length) gConf = 'Medium';
    if (uniq.length === 1) {
      const u = uniq[0];
      if (u.role === 'buyer') { rec = u.g; recWhy = u.why; sup = ''; supWhy = ''; }
      else if (cg && u.g === cg) {
        // Only the client's GSTIN is printed: the client is the supplier, the buyer is unregistered
        sup = u.g; supWhy = u.why || 'the only GSTIN on the invoice (the client\'s)'; rec = ''; b2c = true;
      } else if (u.role === 'seller') { sup = u.g; supWhy = u.why; }
      else { sup = u.g; supWhy = 'the only GSTIN on the invoice'; gConf = 'Medium'; }
    }
    if (sup && !rec && !buyerC.length && cg && sup === cg) b2c = true;
    // Only the buyer's GSTIN could be found, and it is not the client's: the client must be the supplier
    if (!sup && rec && cg && rec !== cg && !(qr && qr.SellerGstin)) {
      sup = cg; supAssumed = true;
      supWhy = 'assumed to be the client: the supplier GSTIN could not be read, and the GSTIN found is the buyer\'s';
      notes.push('The supplier GSTIN could not be read from this file. Because the only GSTIN found is the buyer\'s (' + rec + '), the client (' + cg + ') is taken as the supplier. Please check against the invoice.');
    }
    if (qr) {
      if (qr.SellerGstin) { sup = qr.SellerGstin; supWhy = 'the e-invoice QR code'; supAssumed = false; }
      if (qr.BuyerGstin && qr.BuyerGstin !== 'URP') { rec = qr.BuyerGstin; recWhy = 'the e-invoice QR code'; b2c = false; }
    }
    set('supplierGstin', sup, qr && qr.SellerGstin ? 'High' : supAssumed ? 'Low' : (G.checkGstin(sup).ok ? gConf : 'Low'));
    set('recipientGstin', rec, qr && qr.BuyerGstin ? 'High' : (G.checkGstin(rec).ok ? gConf : 'Low'));
    if (b2c && !rec) conf.recipientGstin = 'Medium';
    src.supplierGstin = supWhy;
    src.recipientGstin = rec ? recWhy : (b2c ? 'Not found – possibly unregistered (B2C)' : '');
    for (const [k, label] of [['supplierGstin', 'Supplier'], ['recipientGstin', 'Recipient']]) {
      const g = f[k];
      if (g) { const c = G.checkGstin(g); if (!c.ok) notes.push(label + ' GSTIN ' + g + ' looks wrong: ' + c.problems[0]); }
    }
    const cons = consC.find(c => c.g !== rec && c.g !== sup);
    f.consigneeGstin = cons ? cons.g : '';
    if (uniq.length > 2) notes.push('More than two GSTINs were found on this invoice. Please check which is the supplier and which is the recipient.');

    // ---- names
    const signName = signatoryName(lines);
    let sName = nameAfterLabel(lines, /\b(seller|supplier|sold\s*by|bill(ed)?\s*from)\b\s*(name|details)?\s*[:\-]?|^\s*sold\s*[:\-]?\s*$/i, read.layout) || signName;
    if (!sName && client && client.gstin && sup === client.gstin && client.name) sName = client.name;
    // Phase 21: the name line just above the supplier's GSTIN (seller block anywhere on the page, e.g. on the right)
    const supOcc = uniq.find(u => u.g === sup && u.line !== undefined && occ.includes(u)) || occ.find(o => o.g === sup);
    if (!sName && supOcc) sName = nameAboveGstin(lines, read.layout, supOcc);
    if (!sName) sName = letterheadName((read.headerLines || []).concat(lines));
    const consName = nameAfterLabel(lines, /\b(ship(ped|ping)?\s*to|consignee)\b\s*(\(.*?\))?\s*[:\-]?/i);
    // Phase 21: more buyer headings – Party Name, Buyer's Name, Name of Buyer, Invoice To, M/s.
    const NOT_NAME = '(?!\\s*(?:gstin|gst\\b|gst\\s*no|address|addr|state|code|phone|ph\\b|mob|pan\\b|e-?mail|contact|city|pin))';
    const R_LABEL = new RegExp('(?<!\\bfor\\s{0,3})(?:\\b(?:bill(?:ed|ing)?\\s*to|buyer(?:\'?s)?|recipient(?:\'?s)?|details\\s*of\\s*(?:receiver|recipient|buyer)|customer(?:\'?s)?|sold\\s*to|invoiced?\\s*to|party|name\\s*of\\s*(?:the\\s*)?(?:buyer|recipient|customer|party|receiver))\\b\\s*(?:name|details)?\\s*(?:\\(.*?\\))?' + NOT_NAME + '\\s*[:\\-]?|\\bm\\s*\\/\\s*s\\b\\.?|\\bmessrs\\b\\.?)', 'i');
    let rName = nameAfterLabel(lines, R_LABEL, read.layout) || consName;
    if (!rName || rName === consName) { const recOcc = occ.find(o => o.g === rec); const n2 = recOcc ? nameAboveGstin(lines, read.layout, recOcc) : ''; if (n2 && (!rName || !consName)) rName = n2; }
    f.consigneeName = consName && consName !== rName ? consName : '';
    const mp = mappingParties || {};
    let sc = 'Medium', rc = 'Medium';
    if (!sName && mp[sup]) { sName = mp[sup]; sc = 'Medium'; notes.push('Supplier name was taken from the ledger mapping.'); }
    if (!rName && mp[rec]) { rName = mp[rec]; rc = 'Medium'; notes.push('Recipient name was taken from the ledger mapping.'); }
    const seen = mp.__names || {};
    if (!sName && sup && seen[sup]) { sName = seen[sup]; sc = 'Medium'; notes.push('Supplier name could not be read; it was taken from an earlier invoice with the same GSTIN.'); }
    if (!rName && rec && seen[rec]) { rName = seen[rec]; rc = 'Medium'; notes.push('Buyer name could not be read; it was taken from an earlier invoice with the same GSTIN.'); }
    const led = mp.__ledgerNames || {};
    if (!sName && sup && led[sup]) { sName = led[sup]; sc = 'Medium'; notes.push('Supplier name could not be read; it was taken from the Tally ledger with the same GSTIN.'); }
    if (!rName && rec && led[rec]) { rName = led[rec]; rc = 'Medium'; notes.push('Buyer name could not be read; it was taken from the Tally ledger with the same GSTIN.'); }
    if (client && client.gstin && rec === client.gstin && client.name) { rName = rName || client.name; }
    if (client && client.gstin && sup === client.gstin && client.name) { sName = sName || client.name; }
    set('supplierName', sName, ocr ? 'Low' : sc);
    set('recipientName', rName, ocr ? 'Low' : rc);
    if (ocr && sName) conf.supplierName = 'Medium';
    if (ocr && rName) conf.recipientName = 'Medium';
    // ---- invoice number
    const INV_EXCL = /\b(e-?way|ack|order|p\.?o\b|challan|irn|ref|original|orig\.|against|buyer'?s|delivery)/i;
    // Phase 24: also "GST/2026-27/ 0145" (space after a slash) and "INV 2026 145" (letters, then numbers with spaces)
    const INV_VAL = /^[\s:#.\-]*((?!(?:dt|dated?|on)\b)[A-Z]{2,5} \d[\dA-Z\/\-]*(?: \d[\dA-Z\/\-]*)*(?=\s{2,}|\s*$|\s+(?:dt|dated?|date)\b)|[A-Z0-9](?:[A-Z0-9\/\-_.]{0,29}[A-Z0-9])?(?:[\/\-] ?[A-Z0-9][A-Z0-9\/\-_.]{0,20}[A-Z0-9]?)?)/i;
    const cleanNo = v => v.replace(/([\/\-]) (?=[A-Z0-9])/gi, '$1').replace(/[.\-\/]+$/, '').trim();
    const invNeed = v => /\d/.test(v) && !/^\d{1,2}[-\/. ][A-Za-z0-9]{1,9}[-\/. ]\d{2,4}$/.test(v) && !G.checkGstin(v.toUpperCase()).ok;
    // Phase 24: also "Invoice Serial No.", "Inv. No. & Dt.", OCR "lnvoice N0"
    const invLabel = /\b(?:tax\s*)?(?:[il1]nv[o0]ice|inv|bill|document|doc|credit\s*note|debit\s*note|cn|dn)\.?\s*(?:serial\s*|sr\.?\s*)?(?:n[o0]|number|num|#)(?![a-z])\.?\s*(?:(?:&|and|\/)\s*(?:date|dt|dated)\b\.?\s*)?/i;
    const isNote = docType === 'Credit Note' || docType === 'Debit Note';
    const nv = isNote ? labelValue(lines, /\b(?:credit|debit)?\s*note\s*(?:no|number|#)\b\.?\s*|\b(?:CN|DN)\s*(?:no|#)\b\.?\s*/i, /^[\s:#.\-]*([A-Z0-9][A-Z0-9\/\-_.]{0,29}[A-Z0-9])/i) : null;
    // Phase 24: first the number on the SAME line as the label (all lines), then the number below the label in the same
    // column, and only then the next line – the next line often starts with the address from the left column ("1st Floor").
    const iv = (nv && /\d/.test(nv.value) ? nv : null) || labelValue(lines, invLabel, INV_VAL, { exclude: INV_EXCL, need: invNeed, lookahead: 0 });
    let invNo = iv && /\d/.test(iv.value) ? cleanNo(iv.value) : '';
    if (!invNo) {
      const vb0 = valueBelow(lines, read.layout, invLabel, INV_VAL, { exclude: INV_EXCL, need: invNeed });
      if (vb0) invNo = cleanNo(vb0.value);
    }
    if (!invNo) {
      const iv2 = labelValue(lines, invLabel, INV_VAL, { exclude: INV_EXCL, need: invNeed });
      if (iv2 && /\d/.test(iv2.value)) invNo = cleanNo(iv2.value);
    }
    if (!invNo && LBL.invoiceNo) {
      const v2 = labelValue(lines, LBL.invoiceNo, /^[\s:#.\-]*([A-Z0-9][A-Z0-9\/\-_.]{0,29}[A-Z0-9])/i, { exclude: /e-?way|ack|order|p\.?o\.?|challan|irn|original|orig\.|against/i });
      if (v2 && /\d/.test(v2.value)) invNo = v2.value.replace(/[.\-\/]+$/, '');
    }
    if (/^(dated?|date)$/i.test(invNo)) invNo = '';
    let invBelow = false;
    if (!invNo) {   // Phase 16: "Invoice No." in a box or header band, the number printed below it
      const vb = valueBelow(lines, read.layout, invLabel, INV_VAL, { exclude: INV_EXCL, need: invNeed });
      if (vb) { invNo = vb.value.replace(/[.\-\/]+$/, ''); invBelow = true; }
    }
    if (!invNo && !isNote) {   // Phase 16: some bills print the number as "Ref." / "Ref. No."
      const REF = /\bref(?:erence)?\.?\s*(?:no\.?|number|#)?\s*[:\-]?\s*/i;
      const REF_EXCL = /(supplier|buyer|other|order|our|your|party|customer)'?s?\s*ref|\b(irn|ack|e-?way|p\.?o\b)/i;
      const rv = labelValue(lines, REF, INV_VAL, { exclude: REF_EXCL });
      if (rv && invNeed(rv.value)) invNo = rv.value.replace(/[.\-\/]+$/, '');
      else { const rb = valueBelow(lines, read.layout, REF, INV_VAL, { exclude: REF_EXCL, need: invNeed }); if (rb) invNo = rb.value.replace(/[.\-\/]+$/, ''); }
      if (invNo) notes.push('The invoice number was read from the "Ref." label. Please check it.');
    }
    if (!invNo && !isNote) {   // Phase 24: a bill book that prints only "No. 0145" near the top
      for (const L of lines.slice(0, 15)) for (const sg of segments(L)) {
        const m = /^\s*N[o0]\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\/\-_.]{0,20})\s*$/i.exec(sg);
        if (m && !invNo && /\d/.test(m[1]) && invNeed(m[1])) invNo = cleanNo(m[1]);
      }
    }
    if (!invNo) {   // Phase 21: "# INV-000452" printed under the "TAX INVOICE" title (Zoho and similar)
      for (const L of lines.slice(0, 15)) for (const sg of segments(L)) {
        const m = /^\s*#\s*([A-Z0-9][A-Z0-9\/\-_.]{0,29})\s*$/i.exec(sg);
        if (m && invNeed(m[1]) && !invNo) invNo = m[1].replace(/[.\-\/]+$/, '');
      }
    }
    set('invoiceNo', invNo, invBelow && ocr ? 'Medium' : base);
    if (qr && qr.DocNo) { if (invNo && invNo.toUpperCase() !== String(qr.DocNo).toUpperCase()) notes.push('Invoice number in the QR code (' + qr.DocNo + ') is different from the printed number (' + invNo + '). The QR code value is used.'); set('invoiceNo', String(qr.DocNo), 'High'); }

    // ---- invoice date
    const DATE_VAL = /([0-3]?\d[-\/. ](?:[01]?\d|[A-Za-z]{3,9})[-\/. ,']*\d{2,4}|\d{4}-\d{2}-\d{2})/;
    let dv = (isNote ? labelValue(lines, /\b(?:credit|debit)?\s*note\s*date\b\s*[:\-.]?/i, DATE_VAL) : null)
      || labelValue(lines, /\b(?:invoice|inv|bill|document|doc|tax\s*invoice)\.?\s*date\b\s*[:\-.]?/i, DATE_VAL, { exclude: /\b(original|orig\.|against|ref)/i })
      || labelValue(lines, /\bdated?\b\s*[:\-.]?/i, DATE_VAL, { exclude: /\b(ack|irn|due|e-?way|order|p\.?o\b|challan|supply|delivery|valid|ref)/i });
    if (!dv && LBL.invoiceDate) dv = labelValue(lines, LBL.invoiceDate, DATE_VAL, { exclude: /ack|irn|due|e-?way|order|p\.?o\.?|challan|delivery/i });
    let dateIso = dv ? G.parseDate(dv.value) : '';
    if (!dateIso && iv) { const dm = DATE_VAL.exec(lines[iv.line]); if (dm) dateIso = G.parseDate(dm[1]); }
    let dConf = base;
    if (!dateIso) {   // Phase 16: "Invoice Date" / "Dated" in a box or header band, the date printed below it
      const DATE_LBL = /\b(?:(?:invoice|inv|bill|document|doc)\.?\s*date|dated?)\b/i;
      const db = valueBelow(lines, read.layout, DATE_LBL, DATE_VAL, { exclude: /\b(ack|irn|due|e-?way|order|p\.?o\b|challan|supply|delivery|valid|ref|original|against)/i, need: v => !!G.parseDate(v) });
      if (db) dateIso = G.parseDate(db.value);
    }
    if (!dateIso) {
      const re = new RegExp(DATE_VAL.source, 'g'), txt = lines.slice(0, 25).join('\n'); let any;
      while ((any = re.exec(txt))) { const d = G.parseDate(any[1]); if (d) { dateIso = d; dConf = 'Low'; break; } re.lastIndex = any.index + 1; }
    }
    set('invoiceDate', dateIso, dConf);
    // ---- credit / debit note: original invoice reference and reason (Rule 53 of the CGST Rules)
    f.origInvNo = ''; f.origInvDate = ''; f.noteReason = '';
    if (isNote) {
      const ORIG = /\b(?:original|orig\.?|against|ref(?:erence)?\.?(?:\s*to)?|relat(?:ing|ed)\s*to)\s*(?:tax\s*)?(?:invoice|inv|bill)\.?\s*(?:no|number|#)?\.?\s*[:\-.]?\s*/i;
      const ov = labelValue(lines, ORIG, /^[\s:#.\-]*([A-Z0-9][A-Z0-9\/\-_.]{0,29}[A-Z0-9])/i);
      if (ov && /\d/.test(ov.value) && !/^date/i.test(ov.value)) f.origInvNo = ov.value.replace(/[.\-\/]+$/, '');
      const od = labelValue(lines, /\b(?:original|orig\.?|against|ref(?:erence)?\.?)\s*(?:tax\s*)?(?:invoice|inv|bill)\.?\s*date\b\s*[:\-.]?/i, DATE_VAL);
      if (od) f.origInvDate = G.parseDate(od.value) || '';
      if (!f.origInvDate && ov) { const L = lines[ov.line], k = L.indexOf(ov.value); const dm = DATE_VAL.exec(L.slice(k + ov.value.length)); if (dm) f.origInvDate = G.parseDate(dm[1]) || ''; }
      const rv = labelValue(lines, /\b(?:reason(?:\s*for\s*(?:issu(?:e|ing)|credit|debit)(?:\s*note)?)?|nature\s*of\s*(?:note|adjustment)|purpose)\s*[:\-]\s*/i, /^\s*(.{3,90}?)\s*$/);
      if (rv) f.noteReason = rv.value.trim();
      if (!f.origInvNo) notes.push('The original invoice number (required on a credit / debit note under Rule 53) was not found. Please type it if it is printed.');
    }
    if (qr && qr.DocDt) { const q = G.parseDate(qr.DocDt); if (q) { if (dateIso && q !== dateIso) notes.push('Invoice date in the QR code is different from the printed date. The QR code value is used.'); set('invoiceDate', q, 'High'); } }

    // ---- IRN / e-way bill / reverse charge / supply type
    const irn = (text.replace(/\s+/g, ' ').match(/\b[0-9a-f]{64}\b/i) || [])[0] || '';
    set('irn', qr && qr.Irn ? qr.Irn : irn, qr && qr.Irn ? 'High' : base);
    if (!f.irn) conf.irn = 'High'; // not mandatory: blank is fine
    const ew = /e[\s-]*way\s*bill\s*(?:no|number)?\.?\s*[:\-]?\s*(\d{4}\s?\d{4}\s?\d{4})/i.exec(text);
    f.ewayBill = ew ? ew[1].replace(/\s/g, '') : ''; conf.ewayBill = ew ? base : 'High';
    const rcm = /reverse\s*charge(?:\s*applicable)?\s*(?:\(y\/n\))?\s*[:\-]?\s*(yes|no|y|n)\b/i.exec(text);
    set('reverseCharge', rcm ? (/^y/i.test(rcm[1]) ? 'Yes' : 'No') : 'No', rcm ? base : 'Medium');
    // ---- Phase 22: MSME / Udyam details of the supplier
    try {
      const ms = findMsme(lines, occ, sup, rec, client);
      if (ms.note) notes.push(ms.note);
      if (ms.udyam) {
        f.msmeUdyam = ms.udyam; f.msmeCategory = ms.cat; f.msmeActivity = ms.act;
        conf.msmeUdyam = ocr ? 'Medium' : 'High';
        notes.push('MSME: the supplier\'s registration ' + ms.udyam + (ms.cat ? ' (' + ms.cat + (ms.act ? ', ' + ms.act : '') + ')' : '') + ' was read from the invoice.');
      } else if (sup && (mp.__msme || {})[sup]) {
        const o = mp.__msme[sup];
        f.msmeUdyam = o.udyam; f.msmeCategory = o.cat || ''; f.msmeActivity = o.act || ''; conf.msmeUdyam = 'Medium';
        notes.push('MSME: no Udyam number is printed on this invoice; ' + o.udyam + ' was taken from an earlier invoice of the same supplier.');
      }
    } catch (e) { console.error(e); }
    let supplyType = 'Regular';
    if (/\bSEZ\b/.test(text)) supplyType = 'SEZ';
    else if (/\bexport\b/i.test(text) && /(LUT|bond|shipping\s*bill|port\s*code)/i.test(text)) supplyType = 'Export';
    if (qr && /SEZ/.test(qr.SupTyp || '')) supplyType = 'SEZ';
    if (qr && /EXP/.test(qr.SupTyp || '')) supplyType = 'Export';
    f.supplyType = supplyType;

    // ---- items and amounts
    const items = parseItems(lines);
    const tax = parseTaxLines(lines);
    const sum = a => G.round2(a.reduce((s, x) => s + x.amt, 0));
    f.cgst = sum(tax.cgst); f.sgst = sum(tax.sgst); f.igst = sum(tax.igst); f.cess = sum(tax.cess);
    if (!f.cgst && !f.sgst && !f.igst) {
      const tt = taxFromTable(lines, read.layout);
      if (tt) { f.cgst = tt.cgst || 0; f.sgst = tt.sgst || 0; f.igst = tt.igst || 0; notes.push('CGST / SGST / IGST were read from the tax summary table of the invoice.'); }
    }
    let taxable = firstMatchAmount(lines, [/\b(total\s*taxable\s*(value|amount)|taxable\s*(value|amount)|assessable\s*value)\b/i, /\b(sub\s*-?\s*total|total\s*before\s*tax|amount\s*before\s*tax|total\s*amount\s*before\s*tax)\b/i]);
    let total = firstMatchAmount(lines, [
      /\b(grand\s*total|total\s*invoice\s*(value|amount)|invoice\s*(total|value)|total\s*amount\s*(payable|after\s*tax)|amount\s*payable|net\s*(amount|payable)|total\s*payable|total\s*value)\b/i,
      /\b(amount\s*due|net\s*total|bill\s*(amount|total|value)|total\s*bill\s*(amount|value)?|invoice\s*amount|total\s*(rs\.?|inr|₹))(?=\W|$)/i,
      /^\s*total\b/i
    ], /before\s*tax|taxable|in\s*words|total\s*tax\b|qty|quantity/i);
    if (taxable === null && LBL.taxable) taxable = firstMatchAmount(lines, [LBL.taxable]);
    if (total === null && LBL.total) total = firstMatchAmount(lines, [LBL.total], /before\s*tax|taxable|in\s*words/i);
    let roundOff = firstMatchAmount(lines, [/\b(round(ed|ing)?\s*-?\s*off|rounding)\b/i]);
    if (roundOff !== null) {
      const rl = lines.find(l => /\b(round(ed|ing)?\s*-?\s*off|rounding)\b/i.test(l));
      if (rl && /(\(-|\(\s*-|-\s*\d|\bless\b|\(\d)/i.test(rl.replace(/round(ed|ing)?\s*-?\s*off/i, ''))) roundOff = -Math.abs(roundOff);
    }
    const itemsTaxable = items.length && items.every(i => i.taxable !== null) ? G.round2(items.reduce((s, i) => s + i.taxable, 0)) : null;
    if (taxable === null && itemsTaxable !== null) taxable = itemsTaxable;
    // Phase 19: CGST and SGST are always equal (each is half the GST rate). If they were read differently,
    // keep the one that fits the invoice (total minus taxable value, or taxable value x printed CGST rate).
    if (!f.igst && Math.abs((f.cgst || 0) - (f.sgst || 0)) > 0.05) {
      const c = f.cgst || 0, s0 = f.sgst || 0, halves = [];
      if (taxable !== null && total !== null) halves.push(G.round2((total - taxable - (f.cess || 0) - (roundOff || 0)) / 2));
      const cr = (tax.cgst.find(x => x.rate !== null) || tax.sgst.find(x => x.rate !== null) || {}).rate;
      if (taxable !== null && cr) halves.push(G.round2(taxable * cr / 100));
      let good = null;
      for (const h of halves) { if (c > 0 && Math.abs(c - h) <= 1) { good = c; break; } if (s0 > 0 && Math.abs(s0 - h) <= 1) { good = s0; break; } }
      if (good === null && (!c || !s0)) good = c || s0;
      if (good !== null) {
        notes.push('CGST was read as ₹' + G.inr(c) + ' and SGST as ₹' + G.inr(s0) + '. CGST and SGST are always equal, so both are set to ₹' + G.inr(good) + '. Please compare with the invoice.');
        f.cgst = f.sgst = good; conf.cgst = conf.sgst = 'Medium';
      } else notes.push('CGST (₹' + G.inr(c) + ') and SGST (₹' + G.inr(s0) + ') were read differently and the tool cannot tell which is right. Please check both.');
    }
    const taxSum = G.round2(f.cgst + f.sgst + f.igst + f.cess);
    if (taxable === null && total !== null && taxSum === 0 && !f.supplierGstin) { taxable = G.round2(total - (roundOff || 0)); notes.push('No GSTIN and no GST on this bill (unregistered party), so the taxable value is the bill total.'); conf.taxable = 'Medium'; }
    if (taxable === null && total !== null) { taxable = G.round2(total - taxSum - (roundOff || 0)); notes.push('Taxable value was not printed clearly. It was worked out as Total minus tax.'); conf.taxable = 'Low'; }
    if (total === null && taxable !== null) { total = G.round2(taxable + taxSum + (roundOff || 0)); notes.push('Invoice total was not found. It was worked out as Taxable value plus tax.'); conf.total = 'Low'; }
    if (qr && qr.TotInvVal) {
      const q = G.num(qr.TotInvVal);
      if (q !== null) { if (total !== null && Math.abs(q - total) > 1) notes.push('Invoice total in the QR code (' + G.inr(q) + ') is different from the printed total (' + G.inr(total) + '). The QR code value is used.'); total = q; }
    }
    // If round-off not printed, infer it when the difference is under ₹1
    if (roundOff === null && taxable !== null && total !== null) {
      const diff = G.round2(total - taxable - taxSum);
      roundOff = Math.abs(diff) < 1 ? diff : 0;
    }
    f.taxable = taxable; f.total = total; f.roundOff = roundOff || 0;
    const arithOk = taxable !== null && total !== null && Math.abs(taxable + taxSum + f.roundOff - total) <= 1;
    const amtConf = arithOk ? 'High' : (ocr ? 'Low' : 'Medium');
    for (const k of ['taxable', 'cgst', 'sgst', 'igst', 'cess', 'roundOff', 'total']) if (!conf[k]) conf[k] = (f[k] === null ? 'Low' : amtConf);
    if (qr && qr.TotInvVal) conf.total = 'High';
    if (!arithOk && taxable !== null && total !== null) notes.push('Taxable value + tax + round-off does not add up to the invoice total. Some amounts may have been misread.');

    // ---- rate-wise breakup
    const rates = buildRates(items, tax, f);
    // Phase 19: the same rule for each rate row
    let rowFix = false;
    for (const r of rates) {
      if (r.igst || !r.rate || Math.abs((r.cgst || 0) - (r.sgst || 0)) <= 0.05) continue;
      const h = G.round2((Number(r.taxable) || 0) * Number(r.rate) / 200);
      if (Math.abs((r.cgst || 0) - h) <= 1) { r.sgst = r.cgst; rowFix = true; } else if (Math.abs((r.sgst || 0) - h) <= 1) { r.cgst = r.sgst; rowFix = true; }
    }
    if (rowFix && rates.length > 1) { f.cgst = G.round2(rates.reduce((a, r) => a + (r.cgst || 0), 0)); f.sgst = G.round2(rates.reduce((a, r) => a + (r.sgst || 0), 0)); }
    // Phase 25: amounts on which GST is not applicable ("not taxable"), e.g. a tour cost of 65,654 + service charge 300 with IGST 18% = 54
    // the rate PRINTED on the bill ("IGST 18%") wins over a rate worked out from the totals (90 / 48,710 would look like 0.25%)
    const printedRate = (() => { const x = (tax.igst || []).find(t => t.rate) || (tax.cgst || []).find(t => t.rate); return x ? G.snapRate(x === (tax.igst || []).find(t => t.rate) ? x.rate : x.rate * 2) : null; })();
    if (rates.length === 1 && Number(rates[0].taxable) > 0 && (Number(rates[0].rate) > 0 || printedRate)) {
      const r0 = rates[0], tx0 = (Number(r0.cgst) || 0) + (Number(r0.sgst) || 0) + (Number(r0.igst) || 0);
      const useRate = printedRate && Number(printedRate) > 0 ? Number(printedRate) : Number(r0.rate);
      const base = G.round2(tx0 * 100 / useRate);
      const rest = G.round2(Number(r0.taxable) - base);
      const printed = v => { const s = G.inr(v), t = v.toFixed(2); return text.includes(s) || text.includes(t); };
      if (tx0 > 0 && base > 0 && rest >= 1 && Math.abs(G.round2(base * useRate / 100) - tx0) <= 0.05 && printed(base) && printed(rest)) {
        r0.taxable = base; r0.rate = useRate;
        rates.push({ rate: 0, taxable: rest, cgst: 0, sgst: 0, igst: 0, cess: 0, nt: 'Non-GST' });
        notes.push('GST is charged only on ₹' + G.inr(base) + '. The other ₹' + G.inr(rest) + ' was put in the "Not taxable" column (GST not applicable). Please check.');
      }
    }
    if (rates.some(r => Number(r.rate) > 0)) for (const r of rates) {
      if (!r.nt && r.rate !== '' && Number(r.rate) === 0 && Number(r.taxable) > 0 && !((r.cgst || 0) + (r.sgst || 0) + (r.igst || 0) + (r.cess || 0))) r.nt = 'Non-GST';
    }
    if (rates.some(r => r.nt)) {
      f.nonGst = G.round2(rates.filter(r => r.nt).reduce((a, r) => a + (Number(r.taxable) || 0), 0));
      f.taxable = G.round2(rates.filter(r => !r.nt).reduce((a, r) => a + (Number(r.taxable) || 0), 0));
    }
    f.hsnList = [...new Set(items.map(i => i.hsn).filter(Boolean))];
    if (!f.hsnList.length && qr && qr.MainHsnCode) f.hsnList = [String(qr.MainHsnCode)];
    if (!f.hsnList.length) {
      const hm = /\b(?:hsn|sac)(?:\s*code)?\s*[:\-]?\s*(\d{4,8})\b/i.exec(text);
      if (hm) f.hsnList = [hm[1]];
    }
    conf.hsn = f.hsnList.length ? base : 'Low';

    // ---- place of supply, in this order:
    // (a) the "Place of Supply" field; (b) the "Shipping To" state, for goods;
    // (c) the first 2 digits of the recipient's GSTIN; (d) the "Billing To" state.
    const services = f.hsnList.length > 0 && f.hsnList.every(h => /^99/.test(h));
    let posCode = '', posConf = base;
    const pos = labelValue(lines, /place\s*of\s*supply\s*[:\-]?/i, /^[\s:\-]*([A-Za-z0-9 &().\-]{2,40})/);
    if (pos) posCode = G.stateCodeFromText(pos.value);
    if (!posCode && LBL.posCode) {
      const p2 = labelValue(lines, LBL.posCode, /^[\s:\-]*([A-Za-z0-9 &().\-]{2,40})/);
      if (p2) posCode = G.stateCodeFromText(p2.value);
    }
    if (posCode) src.posCode = 'the "Place of Supply" field on the invoice';
    if (!posCode && !services) {
      const c = addressState(sectionBlock(lines, /\b(ship(ped|ping)?\s*to|consignee|deliver(y|ed)?\s*(to|at|address))\b/i));
      if (c) { posCode = c; posConf = 'Medium'; src.posCode = 'the state in the "Shipping To" address (goods)'; }
    }
    if (!posCode && f.recipientGstin && G.STATES[f.recipientGstin.slice(0, 2)]) {
      posCode = f.recipientGstin.slice(0, 2); posConf = 'Medium';
      src.posCode = 'the first 2 digits of the recipient GSTIN (' + f.recipientGstin + ')';
    }
    if (!posCode) {
      const c = addressState(sectionBlock(lines, /\b(bill(ed|ing)?\s*to|buyer|sold\s*to|customer)\b/i));
      if (c) { posCode = c; posConf = 'Low'; src.posCode = 'the state in the "Billing To" address'; }
    }
    if (posCode && !/Place of Supply/.test(src.posCode)) notes.push('"Place of Supply" is not printed on the invoice. It was taken from ' + src.posCode + '.');
    src.posCodeValue = posCode;
    set('posCode', posCode, posConf);
    f.placeOfSupply = posCode ? G.STATES[posCode] || '' : '';

    // ---- sale or purchase?
    let kind = 'Unclassified';
    const cls = window.Classify && client ? window.Classify.classify({ f, src, rawText: text + '\n' + (read.headerLines || []).join('\n') }, client) : null;
    if (cls) kind = cls.kind;
    else if (cg && f.supplierGstin === cg) kind = 'Sale';
    else if (cg && f.recipientGstin === cg) kind = 'Purchase';
    if (kind !== 'Unclassified') { /* found */ }
    else if (cg && uniq.some(u => u.g === cg)) notes.push('The client\'s GSTIN is on this invoice, but the tool could not tell whether the client is the supplier or the recipient. Please choose Sale or Purchase.');
    else if (cg) notes.push('The client\'s GSTIN (' + cg + ') was not found on this invoice. Please check that the invoice belongs to this client, and choose Sale or Purchase.');

    // ---- status (extraction quality; GST checks come in Phase 2)
    const keyFields = ['invoiceNo', 'invoiceDate', 'supplierGstin', 'taxable', 'total'];
    let status = 'OK';
    if (!lines.length && !qr) status = 'Error';
    else if (!f.invoiceNo && f.total === null) status = 'Error';
    else if (kind === 'Unclassified' || keyFields.some(k => conf[k] === 'Low') || !arithOk) status = 'Needs Review';
    if (!lines.length && !qr) notes.push('No text could be read from this file.');
    if (read.ocrConf !== null && read.ocrConf !== undefined && read.ocrConf < 60) notes.push('The scan quality is poor (OCR confidence ' + Math.round(read.ocrConf) + '%). Please check all values carefully.');

    const hl = read.headerLines || [];
    // the text kept with the invoice is the original one (copy marks not blanked)
    const raw0 = (read0.lines || []).join('\n'), hl0 = read0.headerLines || [];
    const raw = hl0.length ? '--- Page header (letterhead, read by OCR) ---\n' + hl0.join('\n') + '\n--- Page text ---\n' + raw0 : raw0;
    const res = { docType, kind, f, conf, src, items, rates, notes, status, rawText: raw };
    // A learned format for this supplier (Formats page) is used first
    if (window.Formats && client) { try { window.Formats.applyTo(read, res, client); } catch (e) { console.error(e); res.notes.push('The learned format could not be used: ' + e.message); } }
    res.amountWords = amountInWords(lines);
    const fp = fieldPct(read, res.f, res.conf);
    res.confPct = fp.pct; res.where = fp.where;
    res.hwReason = looksHandwritten(read, fp.pct, res.f);
    return res;
  }

  function buildRates(items, tax, f) {
    const groups = {};
    const add = (r, k, v) => { groups[r] = groups[r] || { rate: r, taxable: 0, cgst: 0, sgst: 0, igst: 0, cess: 0 }; groups[r][k] = G.round2(groups[r][k] + v); };
    const inter = f.igst > 0 && f.cgst === 0;
    if (items.length && items.every(i => i.gstRate !== null && i.taxable !== null)) {
      for (const it of items) {
        add(it.gstRate, 'taxable', it.taxable);
        const t = it.taxable * it.gstRate / 100;
        if (inter) add(it.gstRate, 'igst', t); else { add(it.gstRate, 'cgst', t / 2); add(it.gstRate, 'sgst', t / 2); }
      }
      // keep printed tax totals when they differ only by rounding
      const list = Object.values(groups).map(g => ({ ...g, cgst: G.round2(g.cgst), sgst: G.round2(g.sgst), igst: G.round2(g.igst) }));
      if (list.length === 1) Object.assign(list[0], { cgst: f.cgst, sgst: f.sgst, igst: f.igst, taxable: f.taxable ?? list[0].taxable });
      else {
        // put small rounding differences on the largest row, so the breakup adds up to the printed totals
        const big = list.reduce((a, b) => (b.taxable > a.taxable ? b : a));
        for (const k of ['taxable', 'cgst', 'sgst', 'igst']) {
          if (f[k] === null || f[k] === undefined) continue;
          const diff = G.round2(f[k] - list.reduce((s, r) => s + r[k], 0));
          if (diff && Math.abs(diff) <= 1) big[k] = G.round2(big[k] + diff);
        }
      }
      if (list.length && f.cess) list[0].cess = f.cess;
      return list.sort((a, b) => a.rate - b.rate);
    }
    const ratedLines = [...tax.igst.map(x => ({ k: 'igst', r: x.rate, a: x.amt })), ...tax.cgst.map(x => ({ k: 'cgst', r: x.rate !== null ? x.rate * 2 : null, a: x.amt })), ...tax.sgst.map(x => ({ k: 'sgst', r: x.rate !== null ? x.rate * 2 : null, a: x.amt }))];
    if (ratedLines.length && ratedLines.every(x => x.r !== null && G.snapRate(x.r) !== null) && new Set(ratedLines.map(x => G.snapRate(x.r))).size > 1) {
      for (const x of ratedLines) {
        const r = G.snapRate(x.r);
        add(r, x.k, x.a);
        if (x.k !== 'sgst' && r > 0) add(r, 'taxable', x.k === 'igst' ? x.a * 100 / r : x.a * 200 / r);
      }
      const list = Object.values(groups).map(g => ({ ...g, taxable: G.round2(g.taxable) }));
      if (list.length && f.cess) list[0].cess = f.cess;
      return list.sort((a, b) => a.rate - b.rate);
    }
    // single rate
    const tx = f.cgst + f.sgst + f.igst;
    let r = null;
    if (f.taxable) r = G.snapRate(tx / f.taxable * 100);
    if (r === null && ratedLines.length && ratedLines[0].r !== null) r = G.snapRate(ratedLines[0].r);
    if (r === null && items.length === 1 && items[0].gstRate !== null) r = items[0].gstRate;
    return [{ rate: r === null ? '' : r, taxable: f.taxable ?? 0, cgst: f.cgst, sgst: f.sgst, igst: f.igst, cess: f.cess }];
  }

  /** Render one page for the review screen. Returns {canvas, pages}. */
  async function renderPreview(blob, isPdf, pageNo, password) {
    if (isPdf) {
      const src = { data: new Uint8Array(await blob.arrayBuffer()), isEvalSupported: false };
      if (password) src.password = password;
      const pdf = await pdfjsLib.getDocument(src).promise;
      const pages = pdf.numPages;
      const page = await pdf.getPage(Math.min(Math.max(1, pageNo || 1), pages));
      const c = await renderPdfPage(page, 2.2);
      await pdf.destroy();
      return { canvas: c, pages };
    }
    const bmp = await createImageBitmap(blob);
    const c = makeCanvas(bmp.width, bmp.height);
    c.getContext('2d').drawImage(bmp, 0, 0);
    bmp.close && bmp.close();
    return { canvas: c, pages: 1 };
  }

  // ---------------------------------------------------------------- pick from the picture (Phase 15)
  /** Words -> text: rows from top to bottom, words left to right. */
  function pickWordsText(ws) {
    const rows = [];
    for (const w of ws.slice().sort((a, b) => (a.y0 + a.y1) - (b.y0 + b.y1))) {
      const cy = (w.y0 + w.y1) / 2, h = Math.max(1e-6, w.y1 - w.y0);
      let row = rows.find(r => Math.abs(r.cy - cy) <= Math.max(h, r.h) * 0.55);
      if (!row) { row = { cy, h, ws: [] }; rows.push(row); }
      row.ws.push(w);
    }
    return rows.sort((a, b) => a.cy - b.cy).map(r => r.ws.sort((a, b) => a.x0 - b.x0).map(w => w.s).join(' ')).join(' ').replace(/\s+/g, ' ').trim();
  }
  /** The group of words on one row around x (groups are split at wide gaps, like table cells). */
  function pickGroupAt(ws, x, y) {
    if (!ws.length) return [];
    let row = ws.filter(w => w.y0 <= y && w.y1 >= y);
    if (!row.length) {
      const near = ws.reduce((b, w) => Math.abs((w.y0 + w.y1) / 2 - y) < Math.abs((b.y0 + b.y1) / 2 - y) ? w : b, ws[0]);
      const cy = (near.y0 + near.y1) / 2, h = near.y1 - near.y0;
      row = ws.filter(w => Math.abs((w.y0 + w.y1) / 2 - cy) <= h * 0.6);
    }
    row.sort((a, b) => a.x0 - b.x0);
    const groups = []; let g = null, end = null;
    for (const w of row) {
      const cw = (w.x1 - w.x0) / Math.max(1, w.s.length);
      if (end === null || w.x0 - end > Math.max(cw * 2.2, (w.y1 - w.y0) * 1.1)) { g = []; groups.push(g); }
      g.push(w); end = w.x1;
    }
    const dist = gr => { const a = gr[0].x0, b = gr[gr.length - 1].x1; return x < a ? a - x : x > b ? x - b : 0; };
    return groups.reduce((b, gr) => dist(gr) < dist(b) ? gr : b, groups[0]);
  }
  /** OCR of one box of a canvas (box in canvas pixels). Words come back in canvas pixels. */
  async function pickOcrBox(canvas, b) {
    const pad = 16;
    const bx = Math.max(0, Math.floor(b.x0)), by = Math.max(0, Math.floor(b.y0));
    const bw = Math.max(4, Math.min(canvas.width - bx, Math.round(b.x1 - b.x0))), bh = Math.max(4, Math.min(canvas.height - by, Math.round(b.y1 - b.y0)));
    const s = Math.max(1, Math.min(3, 2600 / Math.max(bw, bh * 3)));
    const c = makeCanvas(Math.round(bw * s) + pad * 2, Math.round(bh * s) + pad * 2);
    const g = c.getContext('2d');
    g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.imageSmoothingQuality = 'high';
    g.drawImage(canvas, bx, by, bw, bh, pad, pad, bw * s, bh * s);
    enhanceForOcr(c);
    const w = await getOcrWorker();
    const d = (await w.recognize(c)).data;
    return (d.words || []).filter(x => x.text && x.text.trim()).map(x => ({
      s: x.text.trim(), conf: x.confidence,
      x0: bx + (x.bbox.x0 - pad) / s, x1: bx + (x.bbox.x1 - pad) / s, y0: by + (x.bbox.y0 - pad) / s, y1: by + (x.bbox.y1 - pad) / s
    }));
  }
  /** Text items of one PDF page, in page fractions (0..1). Kept for the last page asked. */
  const pickPdfCache = { blob: null, page: 0, items: null };
  async function pickPdfItems(blob, pageNo, password) {
    if (pickPdfCache.blob === blob && pickPdfCache.page === pageNo) return pickPdfCache.items;
    const src = { data: new Uint8Array(await blob.arrayBuffer()), isEvalSupported: false };
    if (password) src.password = password;
    const pdf = await pdfjsLib.getDocument(src).promise;
    try {
      const page = await pdf.getPage(pageNo), vp = page.getViewport({ scale: 1 });
      const tc = await page.getTextContent();
      const items = [];
      for (const it of tc.items) {
        if (!it.str || !it.str.trim()) continue;
        const t = pdfjsLib.Util.transform(vp.transform, it.transform);
        const h = Math.hypot(t[2], t[3]) || 8, x = t[4], y = t[5];
        items.push({ s: it.str.trim(), x0: x / vp.width, x1: (x + (it.width || h * it.str.length * 0.5)) / vp.width, y0: (y - h) / vp.height, y1: (y + h * 0.2) / vp.height });
      }
      Object.assign(pickPdfCache, { blob, page: pageNo, items });
      return items;
    } finally { await pdf.destroy(); }
  }
  /**
   * Read what the user marked on the picture. o: {canvas, box: {x0,y0,x1,y1} | point: {x,y} (canvas pixels),
   * blob, isPdf, page, password, useText}. Returns {text, box (canvas pixels), via: 'pdf text' | 'OCR', conf}.
   * The PDF's own text is used when the page has it (exact); otherwise the marked part is read by OCR.
   */
  async function pick(o) {
    const cv = o.canvas, W = cv.width, H = cv.height;
    const toPx = w => ({ s: w.s, x0: w.x0 * W, x1: w.x1 * W, y0: w.y0 * H, y1: w.y1 * H });
    const finish = (ws, via) => {
      if (!ws.length) return { text: '', box: o.box || null, via, conf: 0 };
      const box = { x0: Math.min(...ws.map(w => w.x0)), y0: Math.min(...ws.map(w => w.y0)), x1: Math.max(...ws.map(w => w.x1)), y1: Math.max(...ws.map(w => w.y1)) };
      const cs = ws.filter(w => typeof w.conf === 'number');
      return { text: pickWordsText(ws), box, via, conf: cs.length ? Math.round(cs.reduce((a, w) => a + w.conf, 0) / cs.length) : 100 };
    };
    if (o.useText && o.isPdf && o.blob) {
      try {
        const items = (await pickPdfItems(o.blob, o.page || 1, o.password)).map(toPx);
        if (items.length) {
          let ws;
          if (o.box) ws = items.filter(w => { const cx = (w.x0 + w.x1) / 2, cy = (w.y0 + w.y1) / 2; return cx >= o.box.x0 && cx <= o.box.x1 && cy >= o.box.y0 && cy <= o.box.y1; });
          else ws = pickGroupAt(items.filter(w => Math.abs((w.y0 + w.y1) / 2 - o.point.y) < H * 0.02), o.point.x, o.point.y);
          if (ws.length) return finish(ws, 'pdf text');
        }
      } catch (e) { console.warn('pick: PDF text not available', e); }
    }
    let res;
    if (o.box) res = finish(await pickOcrBox(cv, o.box), 'OCR');
    else {
      const lh = Math.max(14, H * 0.016);
      const ws = await pickOcrBox(cv, { x0: 0, x1: W, y0: Math.max(0, o.point.y - lh), y1: Math.min(H, o.point.y + lh) });
      res = finish(pickGroupAt(ws, o.point.x, o.point.y), 'OCR');
    }
    // Phase 27: on a handwritten bill, or when the normal reading is unsure, also ask the handwriting reader
    if (o.handwriting !== false && !IS_FILE && window.HW && HW.available() && (o.handwriting || !res.text || res.conf < 80)) {
      const b = o.box || res.box;
      if (b && b.x1 - b.x0 > 6 && b.y1 - b.y0 > 6) {
        const p = Math.max(4, (b.y1 - b.y0) * 0.15);
        const x0 = Math.max(0, b.x0 - p), y0 = Math.max(0, b.y0 - p), x1 = Math.min(W, b.x1 + p), y1 = Math.min(H, b.y1 + p);
        try {
          const hw = await HW.readBox(cropCanvas(cv, x0, y0, x1 - x0, y1 - y0, 1));
          if (hw && hw !== res.text) {
            const ocrFirst = !!res.text;   // tests: the normal reading is usually as good; the handwriting reading is a second opinion only
            res = ocrFirst ? Object.assign(res, { alt: { text: hw, via: 'handwriting reader' } })
              : { text: hw, box: res.box || o.box, via: 'handwriting reader', conf: null, alt: res.text ? { text: res.text, via: 'OCR', conf: res.conf } : null };
          } else if (hw) res.hwSame = true;
        } catch (e) { res.hwError = e && e.message || String(e); }
      }
    }
    return res;
  }

  setLabels(null);
  window.Extract = {
    readFile, parseInvoice, splitPages, subRead, MAX_PAGES: 50, renderPreview, checkOcr, pick, repairGstin, PCT_FIELDS, wordsToNumber, rotateCanvas: (c, d) => rotated(c, d), decodeEinvoiceQr, IS_FILE, setLabels, DEFAULT_LABELS, LABEL_FIELDS,
    _t: { itemsToLines, parseItems, parseTaxLines, moneyTokens, repairGstin, skewAngle, cleanForOcr, imageFileToCanvas, ocrCanvas, renderPdfPage, removeShadow, rotated, cropCanvas, ocrPage },
    _fmt: { segments, labelValue, addressState, sectionBlock, cleanName, isBuyerHeading: s => BUYER_SECTION_RE.test(s), posLabel: () => LBL.posCode }
  };
})();
