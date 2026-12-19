/* Reads Excel/CSV and writes Excel/Word files. Written for this project; no outside library. */
(function (root) {
  "use strict";
  const enc = new TextEncoder(), dec = new TextDecoder();
  const X = s => String(s ?? "").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const CRC = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  const crc = b => { let c = 0xFFFFFFFF; for (const x of b) c = CRC[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };

  function zip(files) {
    const parts = [], dir = []; let off = 0, n = 0;
    for (const [name, text] of Object.entries(files)) {
      const nm = enc.encode(name), data = enc.encode(text), c = crc(data);
      const h = new DataView(new ArrayBuffer(30)); h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(12, 0x21, true);
      h.setUint32(14, c, true); h.setUint32(18, data.length, true); h.setUint32(22, data.length, true); h.setUint16(26, nm.length, true);
      const d = new DataView(new ArrayBuffer(46)); d.setUint32(0, 0x02014b50, true); d.setUint16(4, 20, true); d.setUint16(6, 20, true); d.setUint16(14, 0x21, true);
      d.setUint32(16, c, true); d.setUint32(20, data.length, true); d.setUint32(24, data.length, true); d.setUint16(28, nm.length, true); d.setUint32(42, off, true);
      parts.push(h.buffer, nm, data); dir.push(d.buffer, nm); off += 30 + nm.length + data.length; n++;
    }
    const size = dir.reduce((a, b) => a + (b.byteLength), 0), e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, n, true); e.setUint16(10, n, true); e.setUint32(12, size, true); e.setUint32(16, off, true);
    return new Blob([...parts, ...dir, e.buffer]);
  }

  async function unzip(buf) {
    const v = new DataView(buf), u = new Uint8Array(buf), out = {}; let i = buf.byteLength - 22;
    while (i >= 0 && v.getUint32(i, true) !== 0x06054b50) i--;
    if (i < 0) throw new Error("This is not a valid .xlsx file. Old .xls files must be saved again as .xlsx.");
    let n = v.getUint16(i + 10, true), p = v.getUint32(i + 16, true);
    while (n--) {
      const m = v.getUint16(p + 10, true), cs = v.getUint32(p + 20, true), nl = v.getUint16(p + 28, true), o = v.getUint32(p + 42, true);
      const name = dec.decode(u.subarray(p + 46, p + 46 + nl));
      if (/^xl\/(workbook|sharedStrings|_rels\/workbook|worksheets\/sheet)[^/]*$/.test(name)) {
        const s = o + 30 + v.getUint16(o + 26, true) + v.getUint16(o + 28, true), raw = u.subarray(s, s + cs);
        out[name] = m === 0 ? dec.decode(raw) : await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
      }
      p += 46 + nl + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
    }
    return out;
  }
  const xml = t => new DOMParser().parseFromString(t, "application/xml");
  const all = (n, t) => [...n.getElementsByTagNameNS("*", t)];
  const txt = n => all(n, "t").filter(t => t.parentNode.localName !== "rPh").map(t => t.textContent).join("");

  async function readXlsx(buf) {
    const f = await unzip(buf), wb = xml(f["xl/workbook.xml"] || ""), sh = all(wb, "sheet")[0];
    if (!sh) throw new Error("No sheet was found in this file.");
    const id = [...sh.attributes].find(a => a.localName === "id" && a.name !== "sheetId").value;
    const rel = all(xml(f["xl/_rels/workbook.xml.rels"]), "Relationship").find(r => r.getAttribute("Id") === id).getAttribute("Target");
    const path = rel.startsWith("/") ? rel.slice(1) : "xl/" + rel;
    const ss = f["xl/sharedStrings.xml"] ? all(xml(f["xl/sharedStrings.xml"]), "si").map(txt) : [], rows = [];
    for (const r of all(xml(f[path]), "row")) {
      const a = []; let k = 0;
      for (const c of all(r, "c")) {
        const ref = (c.getAttribute("r") || "").replace(/\d/g, ""); if (ref) k = [...ref].reduce((s, x) => s * 26 + x.charCodeAt(0) - 64, 0) - 1;
        const t = c.getAttribute("t"), ve = all(c, "v")[0], val = ve ? ve.textContent : "";
        a[k++] = t === "s" ? ss[+val] : t === "inlineStr" ? txt(c) : t === "str" || t === "d" ? val : t === "e" ? "" : val === "" ? "" : Number(val);
      }
      rows.push(Array.from(a, x => x ?? ""));
    }
    return rows;
  }
  function readCsv(t) {
    const rows = [[]]; let q = false, c = ""; t = t.replace(/^\ufeff/, "");
    for (let i = 0; i < t.length; i++) {
      const x = t[i];
      if (q) { if (x === '"') { if (t[i + 1] === '"') { c += '"'; i++; } else q = false; } else c += x; }
      else if (x === '"') q = true;
      else if (x === ",") { rows.at(-1).push(c); c = ""; }
      else if (x === "\n") { rows.at(-1).push(c); c = ""; rows.push([]); }
      else if (x !== "\r") c += x;
    }
    rows.at(-1).push(c); return rows;
  }
  async function readTable(file) { return /\.csv$/i.test(file.name) ? readCsv(await file.text()) : readXlsx(await file.arrayBuffer()); }

  /* sheets: [{name, widths, rows}] ; a cell is text, number, {h:text} heading or {f:formula, v:value} total */
  function writeXlsx(sheets) {
    const col = i => i > 25 ? String.fromCharCode(64 + Math.floor(i / 26), 65 + i % 26) : String.fromCharCode(65 + i);
    const cell = (c, ref) => c === "" || c == null ? "" : typeof c === "number" ? `<c r="${ref}" s="2"><v>${c}</v></c>`
      : c.f ? `<c r="${ref}" s="3"><f>${X(c.f)}</f><v>${c.v}</v></c>` : `<c r="${ref}" s="${c.h ? 1 : 0}" t="inlineStr"><is><t xml:space="preserve">${X(c.h || c)}</t></is></c>`;
    const f = {
      "[Content_Types].xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("")}</Types>`,
      "_rels/.rels": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
      "xl/workbook.xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>${sheets.map((s, i) => `<sheet name="${X(s.name)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets></workbook>`,
      "xl/_rels/workbook.xml.rels": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${sheets.map((_, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join("")}<Relationship Id="rId${sheets.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`,
      "xl/styles.xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFCDE8CF"/></patternFill></fill></fills><borders count="2"><border/><border><left style="thin"/><right style="thin"/><top style="thin"/><bottom style="thin"/></border></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf/><xf fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf><xf numFmtId="164" applyNumberFormat="1"/><xf numFmtId="164" fontId="1" applyNumberFormat="1" applyFont="1"/></cellXfs></styleSheet>`
    };
    sheets.forEach((s, i) => f[`xl/worksheets/sheet${i + 1}.xml`] = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols>${s.widths.map((w, k) => `<col min="${k + 1}" max="${k + 1}" width="${w}" customWidth="1"/>`).join("")}</cols><sheetData>${s.rows.map((r, y) => `<row r="${y + 1}">${r.map((c, x) => cell(c, col(x) + (y + 1))).join("")}</row>`).join("")}</sheetData></worksheet>`);
    return zip(f);
  }

  /* blocks: {p, b, c(entre), size} or {head, rows, w(percent), r(right columns), total(last row bold)} */
  function writeDocx(blocks) {
    const run = (t, b, z) => `<w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>${b ? "<w:b/>" : ""}<w:sz w:val="${z * 2}"/></w:rPr><w:t xml:space="preserve">${X(t)}</w:t></w:r>`;
    const par = (t, b, al, z, sp) => `<w:p><w:pPr><w:spacing w:after="${sp}"/><w:jc w:val="${al}"/></w:pPr>${run(t, b, z)}</w:p>`;
    const body = blocks.map(k => {
      if (!k.rows) return par(k.p, k.b, k.c ? "center" : "left", k.size || 11, 100);
      const w = k.w.map(x => Math.round(x * 100.6)), z = k.small ? 8 : 10;
      const cell = (t, i, b, sh) => `<w:tc><w:tcPr><w:tcW w:w="${w[i]}" w:type="dxa"/>${sh ? '<w:shd w:val="clear" w:color="auto" w:fill="CDE8CF"/>' : ""}</w:tcPr>${par(t, b, !sh && (k.r || []).includes(i) ? "right" : "left", z, 20)}</w:tc>`;
      const tr = (r, b, sh) => `<w:tr><w:trPr><w:cantSplit/>${sh ? "<w:tblHeader/>" : ""}</w:trPr>${r.map((t, i) => cell(t, i, b, sh)).join("")}</w:tr>`;
      const bd = ["top", "left", "bottom", "right", "insideH", "insideV"].map(s => `<w:${s} w:val="single" w:sz="4" w:space="0" w:color="666666"/>`).join("");
      return `<w:tbl><w:tblPr><w:tblW w:w="${w.reduce((a, b) => a + b)}" w:type="dxa"/><w:tblBorders>${bd}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="60" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>${w.map(x => `<w:gridCol w:w="${x}"/>`).join("")}</w:tblGrid>${k.head ? tr(k.head, true, true) : ""}${k.rows.map((r, i) => tr(r, k.total && i === k.rows.length - 1)).join("")}</w:tbl>` + par("", false, "left", 6, 60);
    }).join("");
    return zip({
      "[Content_Types].xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>`,
      "_rels/.rels": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>`,
      "word/document.xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="900" w:right="900" w:bottom="900" w:left="900" w:header="500" w:footer="500" w:gutter="0"/></w:sectPr></w:body></w:document>`
    });
  }
  function blocksHtml(blocks) {
    return blocks.map(k => k.rows ? `<table class="doc${k.small ? " small" : ""}"><colgroup>${k.w.map(w => `<col style="width:${w}%">`).join("")}</colgroup>${k.head ? `<thead><tr>${k.head.map(h => `<th>${X(h)}</th>`).join("")}</tr></thead>` : ""}<tbody>${k.rows.map((r, i) => `<tr${k.total && i === k.rows.length - 1 ? ' class="tot"' : ""}>${r.map((c, j) => `<td${(k.r || []).includes(j) ? ' class="n"' : ""}>${X(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`
      : `<p style="${k.c ? "text-align:center;" : ""}${k.b ? "font-weight:700;" : ""}font-size:${k.size || 11}pt">${X(k.p) || "&nbsp;"}</p>`).join("");
  }
  function save(blob, name) { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }
  root.Files = { X, readTable, readCsv, writeXlsx, writeDocx, blocksHtml, save };
})(window);
