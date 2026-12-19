/* Minimal offline Word (.docx) writer: turns a report built in the page (headings, KPI tiles,
   tables, SVG charts, suggestion lists, notes) into a landscape A4 Word document. No libraries. */
(function (root) {
  'use strict';
  const X = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '');
  const enc = s => new TextEncoder().encode(s);
  const txt = el => (el.textContent || '').replace(/\s+/g, ' ').trim();

  function run(t, o) {
    o = o || {};
    let pr = '';
    if (o.b) pr += '<w:b/>';
    if (o.i) pr += '<w:i/>';
    if (o.color) pr += '<w:color w:val="' + o.color + '"/>';
    if (o.sz) pr += '<w:sz w:val="' + o.sz + '"/><w:szCs w:val="' + o.sz + '"/>';
    return '<w:r>' + (pr ? '<w:rPr>' + pr + '</w:rPr>' : '') + '<w:t xml:space="preserve">' + X(t) + '</w:t></w:r>';
  }
  function para(runs, o) {
    o = o || {};
    let pr = '';
    if (o.style) pr += '<w:pStyle w:val="' + o.style + '"/>';
    if (o.keep) pr += '<w:keepNext/>';
    if (o.pageBreak) pr += '<w:pageBreakBefore/>';
    if (o.border) pr += '<w:pBdr><w:left w:val="single" w:sz="18" w:space="6" w:color="' + o.border + '"/></w:pBdr><w:ind w:left="160"/>';
    if (o.spacing != null) pr += '<w:spacing w:before="0" w:after="' + o.spacing + '"/>';
    if (o.jc) pr += '<w:jc w:val="' + o.jc + '"/>';
    return '<w:p>' + (pr ? '<w:pPr>' + pr + '</w:pPr>' : '') + runs + '</w:p>';
  }
  function cell(t, o) {
    o = o || {};
    let pr = '<w:tcW w:w="' + (o.w || 0) + '" w:type="' + (o.w ? 'dxa' : 'auto') + '"/>';
    if (o.fill) pr += '<w:shd w:val="clear" w:color="auto" w:fill="' + o.fill + '"/>';
    return '<w:tc><w:tcPr>' + pr + '</w:tcPr>' + para(run(t, { b: o.b, sz: o.sz || 16, color: o.color }), { spacing: 0, jc: o.right ? 'right' : null }) + '</w:tc>';
  }
  function tableXml(rows, o) { // rows: [{cells:[{t,right,b,fill,color}], header}]
    o = o || {};
    const n = Math.max.apply(null, rows.map(r => r.cells.length));
    let x = '<w:tbl><w:tblPr><w:tblStyle w:val="RepTable"/><w:tblW w:w="' + (o.width || 5000) + '" w:type="pct"/><w:tblLayout w:type="autofit"/>' +
      '<w:tblBorders><w:top w:val="single" w:sz="4" w:color="BFC7D1"/><w:bottom w:val="single" w:sz="4" w:color="BFC7D1"/><w:insideH w:val="single" w:sz="2" w:color="E1E5EA"/>' +
      '<w:left w:val="nil"/><w:right w:val="nil"/><w:insideV w:val="nil"/></w:tblBorders><w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>';
    for (let i = 0; i < n; i++) x += '<w:gridCol/>';
    x += '</w:tblGrid>';
    rows.forEach(r => {
      x += '<w:tr>' + (r.header ? '<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' : '<w:trPr><w:cantSplit/></w:trPr>');
      for (let i = 0; i < n; i++) { const c = r.cells[i] || { t: '' }; x += cell(c.t, c); }
      x += '</w:tr>';
    });
    return x + '</w:tbl>' + para('', { spacing: 60 });
  }

  // ---- SVG chart -> PNG
  const SVG_CSS = 'text{font-family:Segoe UI,Arial,sans-serif}.lab{font-size:11.5px;fill:#1b2430}.val{font-size:11.5px;fill:#5b6b7f}.ax{font-size:10px;fill:#5b6b7f}.grid{stroke:#eceff3}';
  function svgToPng(svg) {
    return new Promise(resolve => {
      try {
        const vb = (svg.getAttribute('viewBox') || '0 0 600 300').split(/[\s,]+/).map(Number);
        const w = vb[2] || 600, h = vb[3] || 300, scale = 2;
        const c = svg.cloneNode(true);
        c.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); c.setAttribute('width', w); c.setAttribute('height', h);
        const st = document.createElementNS('http://www.w3.org/2000/svg', 'style'); st.textContent = SVG_CSS; c.insertBefore(st, c.firstChild);
        const src = new XMLSerializer().serializeToString(c);
        const img = new Image();
        img.onload = () => {
          const cv = document.createElement('canvas'); cv.width = w * scale; cv.height = h * scale;
          const g = cv.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(img, 0, 0, cv.width, cv.height);
          cv.toBlob(b => { if (!b) return resolve(null); b.arrayBuffer().then(a => resolve({ data: new Uint8Array(a), w, h })); }, 'image/png');
        };
        img.onerror = () => resolve(null);
        img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(src);
      } catch (e) { resolve(null); }
    });
  }
  function imageXml(id, rid, w, h) {
    const maxW = 8.6 * 914400; let cx = Math.round(w * 9525 * 1.15), cy = Math.round(h * 9525 * 1.15);
    if (cx > maxW) { cy = Math.round(cy * maxW / cx); cx = maxW; }
    return para('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="' + cx + '" cy="' + cy + '"/><wp:docPr id="' + id + '" name="Chart ' + id + '"/>' +
      '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">' +
      '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="' + id + '" name="chart' + id + '.png"/><pic:cNvPicPr/></pic:nvPicPr>' +
      '<pic:blipFill><a:blip r:embed="' + rid + '"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>' +
      '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="' + cx + '" cy="' + cy + '"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>', { spacing: 80 });
  }

  // ---- walk the report DOM
  async function build(rootEl, meta) {
    const body = []; const media = [];
    const LEVEL = { H1: 'Title', H2: 'Heading1', H3: 'Heading2', H4: 'Heading3' };
    async function walk(el) {
      if (el.nodeType !== 1) return;
      const tag = el.tagName, cl = el.classList;
      if (/^(BUTTON|INPUT|SELECT|SCRIPT|STYLE|DATALIST)$/.test(tag) || cl.contains('more') || cl.contains('noexport')) return;
      if (cl.contains('print-cover')) {
        body.push(para('', { spacing: 1800 }));
        el.querySelectorAll('h1,h2,p').forEach(h => body.push(para(run(txt(h), { b: h.tagName !== 'P', sz: h.tagName === 'H1' ? 52 : h.tagName === 'H2' ? 36 : 24, color: '1F4E79' }), { jc: 'center', spacing: 200 })));
        return;
      }
      if (cl.contains('print-sec')) { const first = el.firstElementChild; if (first && /^H/.test(first.tagName)) { body.push(para(run(txt(first)), { style: 'Heading1', pageBreak: body.length > 0 && !cl.contains('first'), keep: true })); } for (const c of el.children) if (c !== first) await walk(c); return; }
      if (LEVEL[tag]) { const t = txt(el); if (t) body.push(para(run(t), { style: LEVEL[tag], keep: true })); return; }
      if (cl.contains('kpis')) {
        const tiles = Array.from(el.querySelectorAll('.kpi')); const rows = [];
        for (let i = 0; i < tiles.length; i += 4) {
          const grp = tiles.slice(i, i + 4);
          rows.push({ cells: grp.map(k => ({ t: txt(k.querySelector('.kl') || k), sz: 15, color: '5B6B7F', fill: 'F3F6F9' })) });
          rows.push({ cells: grp.map(k => ({ t: txt(k.querySelector('.kv') || k), b: true, sz: 22, color: k.classList.contains('bad') ? 'C62828' : k.classList.contains('good') ? '2E7D32' : '1B2430' })) });
          if (grp.some(k => k.querySelector('.ks'))) rows.push({ cells: grp.map(k => ({ t: k.querySelector('.ks') ? txt(k.querySelector('.ks')) : '', sz: 14, color: '5B6B7F' })) });
        }
        body.push(tableXml(rows)); return;
      }
      if (cl.contains('legend')) { body.push(para(run(Array.from(el.querySelectorAll('span')).map(txt).join('   ·   '), { sz: 16, color: '5B6B7F' }), { spacing: 40 })); return; }
      if (tag === 'svg' || (tag.toLowerCase() === 'svg')) {
        const png = await svgToPng(el);
        if (png) { media.push(png); const n = media.length; body.push(imageXml(n, 'rImg' + n, png.w, png.h)); }
        return;
      }
      if (tag === 'TABLE') {
        const rows = [];
        el.querySelectorAll('thead tr').forEach(tr => rows.push({ header: true, cells: Array.from(tr.children).map(c => ({ t: txt(c).replace(/[▲▼]/g, '').trim(), b: true, fill: '1F4E79', color: 'FFFFFF', right: c.classList.contains('n') })) }));
        el.querySelectorAll('tbody tr').forEach(tr => { const tot = tr.classList.contains('tot') || tr.classList.contains('sub'); rows.push({ cells: Array.from(tr.children).map(c => ({ t: txt(c), right: c.classList.contains('n'), b: tot, color: c.classList.contains('neg') ? 'C62828' : null })) }); });
        el.querySelectorAll('tfoot tr').forEach(tr => rows.push({ cells: Array.from(tr.children).map(c => ({ t: txt(c), b: true, fill: 'EEF1F5', right: c.classList.contains('n') })) }));
        if (rows.length) body.push(tableXml(rows));
        return;
      }
      if (tag === 'UL' || tag === 'OL') {
        for (const li of el.children) {
          const tagEl = li.querySelector('.tag'); const lvl = li.className;
          const col = /high/.test(lvl) ? 'C62828' : /medium/.test(lvl) ? 'E08A00' : /good/.test(lvl) ? '2E7D32' : '1F4E79';
          const rest = txt(li).slice(tagEl ? txt(tagEl).length : 0).trim();
          body.push(para((tagEl ? run(txt(tagEl) + '  ', { b: true, color: col, sz: 18 }) : run('• ', { sz: 18 })) + run(rest, { sz: 18 }), { border: col, spacing: 80 }));
        }
        return;
      }
      if (tag === 'P' || (el.children.length === 0 && txt(el))) {
        const t = txt(el); if (t) body.push(para(run(t, { sz: 17, i: cl.contains('note'), color: cl.contains('note') || cl.contains('empty') ? '5B6B7F' : null }), { spacing: 80 }));
        return;
      }
      for (const c of Array.from(el.children)) await walk(c);
    }
    await walk(rootEl);
    return pack(body.join(''), media, meta || {});
  }

  function pack(bodyXml, media, meta) {
    const footer = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
      para(run((meta.footer || '') + '   Page ', { sz: 14, color: '5B6B7F' }) + '<w:r><w:rPr><w:sz w:val="14"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:rPr><w:sz w:val="14"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:rPr><w:sz w:val="14"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r>', { jc: 'right' }) + '</w:ftr>';
    const doc = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>' +
      bodyXml + '<w:sectPr><w:footerReference w:type="default" r:id="rFtr"/><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" w:header="360" w:footer="360" w:gutter="0"/></w:sectPr></w:body></w:document>';
    const styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
      '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/><w:sz w:val="18"/><w:szCs w:val="18"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="60" w:line="252" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>' +
      '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>' +
      '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="120"/></w:pPr><w:rPr><w:b/><w:color w:val="1F4E79"/><w:sz w:val="40"/></w:rPr></w:style>' +
      '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="8" w:space="2" w:color="1F4E79"/></w:pBdr><w:spacing w:before="120" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="1F4E79"/><w:sz w:val="32"/></w:rPr></w:style>' +
      '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:color w:val="1B2430"/><w:sz w:val="22"/></w:rPr></w:style>' +
      '<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:sz w:val="20"/></w:rPr></w:style>' +
      '<w:style w:type="table" w:styleId="RepTable"><w:name w:val="Report Table"/><w:tblPr><w:tblCellMar><w:top w:w="20" w:type="dxa"/><w:bottom w:w="20" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style></w:styles>';
    let ct = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>' +
      '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>';
    const rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>';
    let drels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rFtr" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>';
    media.forEach((m, i) => { drels += '<Relationship Id="rImg' + (i + 1) + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/chart' + (i + 1) + '.png"/>'; });
    drels += '</Relationships>';
    const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z');
    const core = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>' + X(meta.title || 'Report') + '</dc:title><dc:creator>Tally Business Dashboard</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">' + now + '</dcterms:created></cp:coreProperties>';
    const files = [{ name: '[Content_Types].xml', data: enc(ct) }, { name: '_rels/.rels', data: enc(rels) }, { name: 'docProps/core.xml', data: enc(core) },
      { name: 'word/document.xml', data: enc(doc) }, { name: 'word/styles.xml', data: enc(styles) }, { name: 'word/footer1.xml', data: enc(footer) }, { name: 'word/_rels/document.xml.rels', data: enc(drels) }];
    media.forEach((m, i) => files.push({ name: 'word/media/chart' + (i + 1) + '.png', data: m.data }));
    return new Blob([root.XLSX.zip(files)], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
  }

  root.DOCX = { build };
})(this);
