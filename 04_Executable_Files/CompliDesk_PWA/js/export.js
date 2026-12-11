/* CompliDesk AI - Word (.docx) and Excel (.xlsx) export without any library,
   so it works offline on phone and laptop. Files are standard Office Open XML in a ZIP. */
(function (CD) {
  "use strict";
  const U = CD.U;
  const X = (CD.EXPORT = {});

  /* ---------------------------------------------------------------- ZIP (store, no compression) */
  const CRC = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    return t;
  })();
  const crc32 = (b) => { let c = 0xffffffff; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const enc = (s) => new TextEncoder().encode(s);
  X.zip = function (files) {
    const parts = [], central = [];
    let offset = 0;
    files.forEach(([name, text]) => {
      const data = typeof text === "string" ? enc(text) : text;
      const nm = enc(name), crc = crc32(data);
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true);
      h.setUint16(10, 0, true); h.setUint16(12, 0x21, true); h.setUint32(14, crc, true); h.setUint32(18, data.length, true);
      h.setUint32(22, data.length, true); h.setUint16(26, nm.length, true); h.setUint16(28, 0, true);
      parts.push(new Uint8Array(h.buffer), nm, data);
      const c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true); c.setUint16(10, 0, true);
      c.setUint16(12, 0, true); c.setUint16(14, 0x21, true); c.setUint32(16, crc, true); c.setUint32(20, data.length, true); c.setUint32(24, data.length, true);
      c.setUint16(28, nm.length, true); c.setUint32(42, offset, true);
      central.push(new Uint8Array(c.buffer), nm);
      offset += 30 + nm.length + data.length;
    });
    const cSize = central.reduce((a, b) => a + b.length, 0);
    const end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
    end.setUint32(12, cSize, true); end.setUint32(16, offset, true);
    const all = parts.concat(central, [new Uint8Array(end.buffer)]);
    const out = new Uint8Array(all.reduce((a, b) => a + b.length, 0));
    let p = 0;
    all.forEach((b) => { out.set(b, p); p += b.length; });
    return out;
  };

  const xml = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "");

  /* ---------------------------------------------------------------- DOCX from CompliDesk markup */
  X.docx = function (text, title) {
    const run = (t, o = {}) => "<w:r><w:rPr>" + (o.b ? "<w:b/>" : "") + (o.i ? "<w:i/>" : "") + (o.sz ? '<w:sz w:val="' + o.sz + '"/><w:szCs w:val="' + o.sz + '"/>' : "") + (o.color ? '<w:color w:val="' + o.color + '"/>' : "") + '</w:rPr><w:t xml:space="preserve">' + xml(t) + "</w:t></w:r>";
    const para = (t, o = {}) => '<w:p><w:pPr><w:spacing w:after="' + (o.after == null ? 100 : o.after) + '" w:line="276" w:lineRule="auto"/>' + (o.jc ? '<w:jc w:val="' + o.jc + '"/>' : '<w:jc w:val="both"/>') + (o.keep ? "<w:keepNext/>" : "") + "</w:pPr>" + (t === "" ? "" : run(t, o)) + "</w:p>";
    const body = [];
    let table = null;
    const flush = () => {
      if (!table) return;
      const cols = Math.max(...table.map((r) => r.length));
      const w = Math.floor(9000 / cols);
      const b = '<w:top w:val="single" w:sz="4" w:color="999999"/><w:left w:val="single" w:sz="4" w:color="999999"/><w:bottom w:val="single" w:sz="4" w:color="999999"/><w:right w:val="single" w:sz="4" w:color="999999"/>';
      body.push('<w:tbl><w:tblPr><w:tblW w:w="' + w * cols + '" w:type="dxa"/><w:tblBorders>' + b + '<w:insideH w:val="single" w:sz="4" w:color="999999"/><w:insideV w:val="single" w:sz="4" w:color="999999"/></w:tblBorders></w:tblPr><w:tblGrid>' + '<w:gridCol w:w="' + w + '"/>'.repeat(cols) + "</w:tblGrid>" +
        table.map((r, i) => "<w:tr>" + r.map((c, j) => '<w:tc><w:tcPr><w:tcW w:w="' + w + '" w:type="dxa"/>' + (i === 0 ? '<w:shd w:val="clear" w:color="auto" w:fill="DCE3F0"/>' : "") + '</w:tcPr><w:p><w:pPr><w:spacing w:after="0"/>' + (j > 0 ? '<w:jc w:val="right"/>' : "") + "</w:pPr>" + run(c, { b: i === 0, sz: 20 }) + "</w:p></w:tc>").join("") + "</w:tr>").join("") + "</w:tbl>");
      body.push(para("", { after: 60 }));
      table = null;
    };
    String(text || "").split("\n").forEach((l) => {
      if (/^\|.*\|\s*$/.test(l)) { (table = table || []).push(l.trim().slice(1, -1).split("|").map((x) => x.trim())); return; }
      flush();
      if (l.startsWith("# ")) body.push(para(l.slice(2), { b: true, sz: 28, jc: "center", after: 60 }));
      else if (l.startsWith("## ")) body.push(para(l.slice(3), { b: true, keep: true, after: 60 }));
      else if (l.startsWith("^ ")) body.push(para(l.slice(2), { jc: "center", after: 20, sz: 20 }));
      else if (/^\*\*.*\*\*$/.test(l)) body.push(para(l.slice(2, -2), { b: true }));
      else if (/^\[Internal/.test(l)) body.push(para(l, { i: true, color: "9A6700", sz: 18 }));
      else body.push(para(l, { jc: l.trim() === "" ? null : "both", after: l.trim() === "" ? 0 : 100 }));
    });
    flush();
    const doc = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + body.join("") +
      '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>';
    const styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="23"/><w:szCs w:val="23"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>';
    return X.zip([
      ["[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>'],
      ["_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>'],
      ["word/_rels/document.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'],
      ["word/document.xml", doc],
      ["word/styles.xml", styles],
      ["docProps/core.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>' + xml(title || "CompliDesk AI document") + "</dc:title><dc:creator>CompliDesk AI</dc:creator></cp:coreProperties>"],
    ]);
  };

  /* ---------------------------------------------------------------- XLSX: sheets = [{name, rows:[[...]], widths:[...]}] */
  X.xlsx = function (sheets) {
    const col = (i) => { let s = ""; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; };
    const files = [];
    sheets.forEach((sh, si) => {
      const rows = sh.rows.map((r, ri) => '<row r="' + (ri + 1) + '">' + r.map((v, ci) => {
        const ref = col(ci) + (ri + 1);
        const st = ri === 0 ? ' s="1"' : sh.fills && sh.fills[ri] && sh.fills[ri][ci] ? ' s="' + sh.fills[ri][ci] + '"' : ' s="2"';
        if (typeof v === "number" && isFinite(v)) return '<c r="' + ref + '"' + (ri === 0 ? st : ' s="3"') + "><v>" + v + "</v></c>";
        return '<c r="' + ref + '" t="inlineStr"' + st + "><is><t xml:space=\"preserve\">" + xml(v) + "</t></is></c>";
      }).join("") + "</row>").join("");
      const cols = (sh.widths || []).map((w, i) => '<col min="' + (i + 1) + '" max="' + (i + 1) + '" width="' + w + '" customWidth="1"/>').join("");
      files.push(["xl/worksheets/sheet" + (si + 1) + ".xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>' + (cols ? "<cols>" + cols + "</cols>" : "") + "<sheetData>" + rows + "</sheetData></worksheet>"]);
    });
    const fill = (rgb) => '<fill><patternFill patternType="solid"><fgColor rgb="FF' + rgb + '"/><bgColor indexed="64"/></patternFill></fill>';
    const styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="[&gt;=10000000]##\\,##\\,##\\,##0;[&gt;=100000]##\\,##\\,##0;##,##0"/></numFmts>' +
      '<fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Arial"/></font></fonts>' +
      '<fills count="6"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>' + fill("1F3864") + fill("F8D7DA") + fill("FFF3CD") + fill("D4EDDA") + "</fills>" +
      '<borders count="2"><border/><border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right><top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom></border></borders>' +
      '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="7">' +
      '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>' +
      '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf>' +
      '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>' +
      '<xf numFmtId="164" fontId="0" fillId="0" borderId="1" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>' +
      '<xf numFmtId="0" fontId="0" fillId="3" borderId="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>' +
      '<xf numFmtId="0" fontId="0" fillId="4" borderId="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>' +
      '<xf numFmtId="0" fontId="0" fillId="5" borderId="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>' +
      "</cellXfs><cellStyles count=\"1\"><cellStyle name=\"Normal\" xfId=\"0\" builtinId=\"0\"/></cellStyles></styleSheet>";
    files.push(["[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + sheets.map((s, i) => '<Override PartName="/xl/worksheets/sheet' + (i + 1) + '.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>').join("") + "</Types>"]);
    files.push(["_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>']);
    files.push(["xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + sheets.map((s, i) => '<sheet name="' + xml(s.name.slice(0, 31)) + '" sheetId="' + (i + 1) + '" r:id="rId' + (i + 1) + '"/>').join("") + "</sheets></workbook>"]);
    files.push(["xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + sheets.map((s, i) => '<Relationship Id="rId' + (i + 1) + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet' + (i + 1) + '.xml"/>').join("") + '<Relationship Id="rId' + (sheets.length + 1) + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>']);
    files.push(["xl/styles.xml", styles]);
    return X.zip(files);
  };

  /* compliance calendar workbook */
  X.calendar = function (result, asOn, firm) {
    const E = CD.ENGINE, S = E.S;
    const st = (s) => ([S.OVERDUE, S.BREACH].includes(s) ? 4 : [S.RELAXED, S.DUE_SOON, S.CHECK, S.FILED_LATE, S.HELD_LATE].includes(s) ? 5 : [S.FILED, S.HELD, S.COMPLIANT].includes(s) ? 6 : 2);
    const items = result.items.slice().sort((a, b) => (a.company < b.company ? -1 : a.company > b.company ? 1 : (a.due || 0) - (b.due || 0)));
    const rows = [["Company", "FY / Period", "Compliance", "Form", "Provision", "Due date", "Status", "Filed / held on", "MCA relaxation till", "Days late", "Est. additional fee (Rs.)", "Remarks"]];
    const fills = [[]];
    items.forEach((i) => {
      rows.push([i.company, i.fy, i.compliance, i.form, i.provision, U.fmt(i.due), i.status, U.fmt(i.filedOn), U.fmt(i.relaxedUntil), i.daysLate || "", i.addlFee || "", i.note]);
      const f = []; f[6] = st(i.status); fills.push(f);
    });
    const drows = [["Director", "DIN", "Check", "Provision", "Status", "Due date", "Detail"]];
    const dfills = [[]];
    result.directors.forEach((f) => { drows.push([f.director, f.din, f.check, f.provision, f.status, U.fmt(f.due), f.detail]); const x = []; x[4] = st(f.status); dfills.push(x); });
    const s = E.summary(result.items);
    const sum = [["CompliDesk AI - compliance summary as on " + U.fmt(asOn), ""], ["Prepared by", firm || ""], ["Overdue", s[S.OVERDUE]], ["Within MCA relaxation", s[S.RELAXED]], ["Due within 30 days", s[S.DUE_SOON]], ["Non-compliant", s[S.BREACH]], ["Additional fee running on overdue items (Rs.)", s.fee], ["Companies with s.164(2) risk", Object.keys(result.flagged).join(", ") || "None"], ["Note", "Law as on " + CD.LAW.AS_ON + ". " + CD.LAW.FEE_NOTE + " Review by the professional is required."]];
    return X.xlsx([
      { name: "Summary", rows: sum, widths: [48, 60] },
      { name: "Compliance Calendar", rows, widths: [30, 12, 40, 14, 40, 12, 18, 12, 12, 9, 12, 60], fills },
      { name: "Director Checks", rows: drows, widths: [26, 12, 30, 44, 16, 12, 70], fills: dfills },
    ]);
  };

  /* save bytes in the browser */
  X.download = function (bytes, filename, mime) {
    const blob = new Blob([bytes], { type: mime || "application/octet-stream" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
  };
  X.MIME = { docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document", xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", json: "application/json" };
  X.safeName = (s) => String(s).replace(/[^A-Za-z0-9 ._-]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 90);
})((globalThis.CD = globalThis.CD || {}));
