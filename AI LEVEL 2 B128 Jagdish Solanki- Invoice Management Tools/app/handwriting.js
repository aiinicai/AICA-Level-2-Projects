/* Handwriting reader (Phase 27): Microsoft TrOCR-small-handwritten (smaller "quantized" version, 64 MB), run on this PC
   with Transformers.js 4.3.2 and the ONNX Runtime engine 1.31.0-dev, all from the tool's own "libs" folder.
   It is loaded only when a handwritten bill needs it. It never uses the internet: remote models are
   switched off, the engine path is local, and the page's security setting blocks every other address. */
(function () {
  'use strict';
  const IS_FILE = location.protocol === 'file:';
  const abs = p => new URL(p, location.href).href;
  const PATH = {
    lib: 'libs/transformers-4.3.2/transformers.min.js',
    wasm: 'libs/onnxruntime-web-1.31.0-dev/ort-wasm-simd-threaded.asyncify.wasm',
    models: 'libs/',
    model: 'trocr-small-handwritten'
  };
  const FILES = [PATH.lib, PATH.wasm, 'libs/trocr-small-handwritten/config.json', 'libs/trocr-small-handwritten/tokenizer.json',
    'libs/trocr-small-handwritten/onnx/encoder_model_quantized.onnx', 'libs/trocr-small-handwritten/onnx/decoder_model_merged_quantized.onnx'];
  let loading = null, reader = null, failed = '';
  let queue = Promise.resolve();   // one line at a time

  function available() { return !IS_FILE && !failed; }

  /** Load the model once (about 5-20 seconds the first time). */
  function load() {
    if (IS_FILE) return Promise.reject(new Error('The handwriting reader works only when the tool is opened with "Start Tool.bat".'));
    if (reader) return Promise.resolve(reader);
    if (loading) return loading;
    loading = (async () => {
      const T = await import(abs(PATH.lib));
      const env = T.env;
      env.allowRemoteModels = false;          // never contact huggingface.co
      env.allowLocalModels = true;
      env.localModelPath = new URL(PATH.models, location.href).pathname;   // a local path (a full address would be treated as remote)
      env.useBrowserCache = false;
      if ('useWasmCache' in env) env.useWasmCache = false;
      env.backends.onnx.wasm.wasmPaths = { wasm: abs(PATH.wasm) };   // never the internet copy of the engine
      env.backends.onnx.wasm.numThreads = 1;
      env.backends.onnx.wasm.proxy = false;
      reader = await T.pipeline('image-to-text', PATH.model, { device: 'wasm', dtype: 'q8' });
      return reader;
    })().catch(e => { loading = null; failed = e && e.message || String(e); throw e; });
    return loading;
  }

  /** A clean picture of one line: grey shades turned into black ink on plain white (the model was
   *  trained on clean scans; a grey or noisy background makes it guess), with a small white margin. */
  function prepare(src) {
    const pad = 8, c = document.createElement('canvas');
    c.width = src.width + pad * 2; c.height = src.height + pad * 2;
    const g = c.getContext('2d');
    g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
    g.drawImage(src, pad, pad);
    const d = g.getImageData(0, 0, c.width, c.height), px = d.data, n = px.length / 4;
    const gray = new Uint8Array(n), hist = new Array(256).fill(0);
    for (let i = 0; i < n; i++) { const v = (px[i * 4] * 0.299 + px[i * 4 + 1] * 0.587 + px[i * 4 + 2] * 0.114) | 0; gray[i] = v; hist[v]++; }
    // Otsu: the shade that best separates ink from paper
    let sum = 0; for (let v = 0; v < 256; v++) sum += v * hist[v];
    let sB = 0, wB = 0, best = 0, thr = 128;
    for (let v = 0; v < 256; v++) {
      wB += hist[v]; if (!wB) continue; const wF = n - wB; if (!wF) break;
      sB += v * hist[v]; const mB = sB / wB, mF = (sum - sB) / wF, between = wB * wF * (mB - mF) * (mB - mF);
      if (between > best) { best = between; thr = v; }
    }
    for (let i = 0; i < n; i++) { const v = gray[i] <= thr ? 0 : 255; px[i * 4] = px[i * 4 + 1] = px[i * 4 + 2] = v; px[i * 4 + 3] = 255; }
    g.putImageData(d, 0, 0);
    return c;
  }
  /** The model sometimes adds a run of zeros or repeats itself at the end of a line: remove that. */
  function tidy(s) {
    s = String(s || '').replace(/\s+/g, ' ').trim();
    s = s.replace(/(\s+0{3,}|\s+0(\s+0){2,})+$/, '');
    s = s.replace(/(\b[^\s]+(?:\s+[^\s]+){0,3}?)(\s+\1){2,}$/i, '$1');
    return s.trim();
  }

  /** Read one line of handwriting from a canvas. Returns the text ('' if nothing). */
  function readLine(canvas) {
    const job = queue.then(async () => {
      const r = await load();
      const out = await r(prepare(canvas), { max_new_tokens: 40 });
      return tidy(out && out[0] && out[0].generated_text);
    });
    queue = job.catch(() => { });
    return job;
  }

  /** Read a box that may hold several lines: cut it into lines by the blank space between them. */
  async function readBox(canvas) {
    const bands = lineBands(canvas);
    const out = [];
    for (const b of bands) {
      const c = document.createElement('canvas');
      c.width = canvas.width; c.height = b.y1 - b.y0;
      c.getContext('2d').drawImage(canvas, 0, b.y0, canvas.width, c.height, 0, 0, canvas.width, c.height);
      const t = await readLine(c);
      if (t) out.push(t);
    }
    return out.join(' ');
  }
  function lineBands(canvas) {
    const W = canvas.width, H = canvas.height;
    if (H < 2 * 40 || H < W * 0.18) return [{ y0: 0, y1: H }];   // a single line
    const d = canvas.getContext('2d').getImageData(0, 0, W, H).data;
    const ink = new Array(H).fill(0);
    for (let y = 0; y < H; y++) { let n = 0; for (let x = 0; x < W; x += 2) { const i = (y * W + x) * 4; if (d[i] + d[i + 1] + d[i + 2] < 384) n++; } ink[y] = n; }
    const thr = Math.max(1, W / 2 * 0.004), bands = [];
    let s = -1;
    for (let y = 0; y <= H; y++) {
      const on = y < H && ink[y] > thr;
      if (on && s < 0) s = y;
      if (!on && s >= 0) { if (y - s >= 8) bands.push({ y0: s, y1: y }); s = -1; }
    }
    if (!bands.length) return [{ y0: 0, y1: H }];
    const m = 6;
    return bands.map(b => ({ y0: Math.max(0, b.y0 - m), y1: Math.min(H, b.y1 + m) }));
  }

  /** For "Check OCR Setup": files present, model loads, a drawn test line is read. */
  async function check() {
    const items = [];
    const item = (ok, text) => items.push({ ok, text, optional: true });
    if (IS_FILE) { item(false, 'Handwriting reader: works only when the tool is opened with "Start Tool.bat".'); return items; }
    let all = true;
    for (const p of FILES) {
      let ok = false;
      try { const r = await fetch(abs(p), { cache: 'no-store' }); ok = r.ok; if (r.body) r.body.cancel(); } catch (e) { ok = false; }
      if (!ok) { all = false; item(false, 'Handwriting reader file MISSING: ' + p + ' (if the tool folder is in OneDrive, right-click the "libs" folder and choose "Always keep on this device")'); }
    }
    if (!all) return items;
    item(true, 'Handwriting reader files (Microsoft TrOCR-small-handwritten, smaller version) found on this PC');
    const t0 = performance.now();
    try {
      await load();
      const c = document.createElement('canvas'); c.width = 520; c.height = 90;
      const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
      g.fillStyle = '#123'; g.font = '46px "Ink Free", "Segoe Print", cursive'; g.fillText('Bill No. 457', 20, 62);
      const got = await readLine(c);
      const ok = /457/.test(got);
      item(ok, 'Handwriting test reading ' + (ok ? 'correct' : 'NOT correct') + ' in ' + ((performance.now() - t0) / 1000).toFixed(1) + ' seconds. Read: "' + got.slice(0, 60) + '"');
    } catch (e) { item(false, 'The handwriting reader could not start: ' + (e && e.message || e)); }
    return items;
  }

  window.HW = { available, load, readLine, readBox, check, get failed() { return failed; } };
})();
