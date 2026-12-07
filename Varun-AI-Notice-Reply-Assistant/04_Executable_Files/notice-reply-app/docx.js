/* Minimal .docx writer (no libraries): paragraphs, tables and a stored (uncompressed) zip. */
(function () {
  function xe(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, ""); }
  function runs(text, o) {
    o = o || {};
    var rp = "<w:rPr>" + (o.b ? "<w:b/>" : "") + (o.i ? "<w:i/>" : "") + (o.u ? '<w:u w:val="single"/>' : "") + (o.sz ? '<w:sz w:val="' + o.sz + '"/><w:szCs w:val="' + o.sz + '"/>' : "") + "</w:rPr>";
    return String(text == null ? "" : text).split("\n").map(function (ln, i) {
      return "<w:r>" + rp + (i ? "<w:br/>" : "") + '<w:t xml:space="preserve">' + xe(ln) + "</w:t></w:r>";
    }).join("");
  }
  /* paragraph: o = {jc, first (first-line indent, twips), after, before, line, rule (bottom border), b, i, u, sz, keep} */
  function p(text, o) {
    o = o || {};
    var pp = "<w:pPr>" + (o.rule ? '<w:pBdr><w:bottom w:val="single" w:sz="8" w:space="1" w:color="000000"/></w:pBdr>' : "") +
      '<w:spacing w:before="' + (o.before || 0) + '" w:after="' + (o.after == null ? 120 : o.after) + '"' + (o.line ? ' w:line="' + o.line + '" w:lineRule="auto"' : "") + "/>" +
      (o.first ? '<w:ind w:firstLine="' + o.first + '"/>' : "") + (o.jc ? '<w:jc w:val="' + o.jc + '"/>' : "") + "</w:pPr>";
    return "<w:p>" + pp + (text === "" || text == null ? "" : runs(text, o)) + "</w:p>";
  }
  function cell(w, inner, o) {
    o = o || {};
    return '<w:tc><w:tcPr><w:tcW w:w="' + w + '" w:type="dxa"/>' + (o.shade ? '<w:shd w:val="clear" w:color="auto" w:fill="E7E7E7"/>' : "") + "</w:tcPr>" + (inner || "") + (/<w:p[ >]/.test((inner || "").slice(-12)) || /<\/w:p>$/.test(inner || "") ? "" : p("", { after: 0 })) + "</w:tc>";
  }
  /* table: cols (array|null), rows (array of arrays), width in twips, o = {grid, sz} */
  function table(cols, rows, width, o) {
    o = o || {};
    var n = Math.max(1, cols ? cols.length : (rows[0] || []).length), w = Math.floor(width / n), W = o.widths || [];
    var b = o.grid === false ? "" : "<w:tblBorders>" + ["top", "left", "bottom", "right", "insideH", "insideV"].map(function (s) { return "<w:" + s + ' w:val="single" w:sz="4" w:space="0" w:color="000000"/>'; }).join("") + "</w:tblBorders>";
    var x = '<w:tbl><w:tblPr><w:tblW w:w="' + width + '" w:type="dxa"/>' + b + '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>';
    for (var i = 0; i < n; i++) x += '<w:gridCol w:w="' + (W[i] || w) + '"/>';
    x += "</w:tblGrid>";
    var so = { sz: o.sz || 18, after: 0 };
    if (cols) x += '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + cols.map(function (c, ci) { return cell(W[ci] || w, p(c, { sz: so.sz, after: 0, b: true }), { shade: true }); }).join("") + "</w:tr>";
    rows.forEach(function (r) {
      x += "<w:tr>";
      for (var j = 0; j < n; j++) x += cell(W[j] || w, p(r[j] || "", { sz: so.sz, after: 0 }));
      x += "</w:tr>";
    });
    return x + "</w:tbl>";
  }
  /* two-column layout: serial number on the left, reply (paragraphs + optional data table) on the right */
  function reply(no, paras, tbl, width) {
    var lw = 760, rw = width - lw, inner = paras.map(function (t) { return p(t, { jc: "both", after: 100 }); }).join("");
    if (tbl && tbl.cols.length) {
      var sz = tbl.cols.length > 8 ? 14 : tbl.cols.length > 5 ? 16 : 18;
      inner += table(tbl.cols, tbl.rows, rw - 140, { sz: sz }) + p("", { after: 60 });
    }
    return '<w:tbl><w:tblPr><w:tblW w:w="' + width + '" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="' + lw + '"/><w:gridCol w:w="' + rw + '"/></w:tblGrid><w:tr>' +
      cell(lw, p(no + ".", { b: true, after: 0 })) + cell(rw, inner) + "</w:tr></w:tbl>" + p("", { after: 40 });
  }

  /* ---- zip (stored) ---- */
  var CRC = (function () { var t = [], c, n, k; for (n = 0; n < 256; n++) { c = n; for (k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  function crc32(b) { var c = 0xFFFFFFFF; for (var i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
  function zip(files) {
    var enc = new TextEncoder(), parts = [], cen = [], off = 0;
    function u16(v) { return [v & 255, (v >> 8) & 255]; }
    function u32(v) { return [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255]; }
    files.forEach(function (f) {
      var nm = enc.encode(f.name), d = enc.encode(f.data), crc = crc32(d);
      var lh = [0x50, 0x4b, 3, 4].concat(u16(20), u16(0x0800), u16(0), u16(0), u16(0x21), u32(crc), u32(d.length), u32(d.length), u16(nm.length), u16(0));
      parts.push(new Uint8Array(lh), nm, d);
      cen.push([new Uint8Array([0x50, 0x4b, 1, 2].concat(u16(20), u16(20), u16(0x0800), u16(0), u16(0), u16(0x21), u32(crc), u32(d.length), u32(d.length), u16(nm.length), u16(0), u16(0), u16(0), u16(0), u32(0), u32(off))), nm]);
      off += lh.length + nm.length + d.length;
    });
    var cs = off;
    cen.forEach(function (c) { parts.push(c[0], c[1]); off += c[0].length + c[1].length; });
    parts.push(new Uint8Array([0x50, 0x4b, 5, 6].concat(u16(0), u16(0), u16(files.length), u16(files.length), u32(off - cs), u32(cs), u16(0))));
    return new Blob(parts, { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
  }
  function pack(bodyXml) {
    var NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
    var doc = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ' + NS + "><w:body>" + bodyXml +
      '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>';
    var styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles ' + NS + '><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Cambria" w:hAnsi="Cambria" w:cs="Cambria" w:eastAsia="Cambria"/><w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>';
    return zip([
      { name: "[Content_Types].xml", data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>' },
      { name: "_rels/.rels", data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>' },
      { name: "word/_rels/document.xml.rels", data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' },
      { name: "word/styles.xml", data: styles },
      { name: "word/document.xml", data: doc }
    ]);
  }
  window.DX = { p: p, table: table, reply: reply, pack: pack, W: 9026 };
})();
