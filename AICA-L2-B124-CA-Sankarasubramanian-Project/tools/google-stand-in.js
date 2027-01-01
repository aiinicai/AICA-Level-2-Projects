/**
 * An in-memory stand-in for the Google services Code.gs uses. The preview page
 * and the tests run the real server code on it. It copies the Sheet behaviours
 * that catch mistakes: formulas run, date-like text is converted unless the
 * cell is plain text, and writing outside the grid is an error.
 */
function createGoogleStandIn() {
  function Sheet(name) { this.name = name; this.max = 1000; this.maxCols = 26; this.cells = []; this.formats = {}; }
  Sheet.prototype = {
    getMaxRows: function () { return this.max; },
    getMaxColumns: function () { return this.maxCols; },
    insertColumnsAfter: function (after, n) { this.maxCols += n; },
    insertRowsAfter: function (after, n) { this.max += n; },
    setFrozenRows: function () {},
    getLastRow: function () {
      for (var r = this.cells.length; r > 0; r--) if (this.cells[r - 1] && this.cells[r - 1].some(function (v) { return v !== '' && v !== undefined; })) return r;
      return 0;
    },
    getRange: function (row, col, rows, cols) {
      var sheet = this;
      if (row < 1 || rows < 1 || row + rows - 1 > sheet.max || col + cols - 1 > sheet.maxCols) throw new Error('Range is outside the sheet: ' + sheet.name);
      var range = {
        getValues: function () {
          var out = [];
          for (var r = 0; r < rows; r++) {
            var line = [];
            for (var c = 0; c < cols; c++) { var v = (sheet.cells[row - 1 + r] || [])[col - 1 + c]; line.push(v === undefined ? '' : v); }
            out.push(line);
          }
          return out;
        },
        setNumberFormat: function (f) { for (var r = 0; r < rows; r++) sheet.formats[row + r] = f; return range; },
        setFontWeight: function () { return range; },
        clearContent: function () { for (var r = 0; r < rows; r++) for (var c = 0; c < cols; c++) if (sheet.cells[row - 1 + r]) sheet.cells[row - 1 + r][col - 1 + c] = ""; return range; },
        setValues: function (values) {
          if (values.length !== rows) throw new Error('Row count does not match');
          values.forEach(function (line, r) {
            if (line.length !== cols) throw new Error('Column count does not match');
            var target = sheet.cells[row - 1 + r] = sheet.cells[row - 1 + r] || [];
            line.forEach(function (v, c) {
              if (typeof v === 'string' && v.charAt(0) === '=') v = '#FORMULA RAN#';
              else if (sheet.formats[row + r] !== '@' && /^\d{4}-\d{2}-\d{2}/.test(v)) v = new Date(v);
              target[col - 1 + c] = v;
            });
          });
          return range;
        }
      };
      return range;
    }
  };
  var sheets = { Sheet1: new Sheet('Sheet1') };
  var book = {
    getSheetByName: function (n) { return sheets[n] || null; },
    insertSheet: function (n) { return sheets[n] = new Sheet(n); },
    deleteSheet: function (s) { delete sheets[s.name]; }
  };
  var cache = {}, properties = {}, locked = false;
  return {
    sheets: sheets,
    clearCache: function () { cache = {}; },
    SpreadsheetApp: {
      getActiveSpreadsheet: function () { return book; },
      flush: function () {},
      getUi: function () { throw new Error('Cannot call SpreadsheetApp.getUi() from this context.'); }
    },
    CacheService: { getScriptCache: function () {
      return {
        get: function (k) { return cache[k] && cache[k].until > Date.now() ? cache[k].value : null; },
        put: function (k, v, seconds) { cache[k] = { value: v, until: Date.now() + seconds * 1000 }; },
        remove: function (k) { delete cache[k]; }
      };
    } },
    PropertiesService: { getScriptProperties: function () {
      return { getProperty: function (k) { return k in properties ? properties[k] : null; }, setProperty: function (k, v) { properties[k] = v; } };
    } },
    LockService: { getScriptLock: function () {
      return { tryLock: function () { if (locked) throw new Error('Nested lock'); return locked = true; }, releaseLock: function () { locked = false; } };
    } },
    Utilities: { getUuid: function () {
      var b = crypto.getRandomValues(new Uint8Array(16));
      b[6] = b[6] & 15 | 64; b[8] = b[8] & 63 | 128;
      return Array.from(b, function (x) { return ('0' + x.toString(16)).slice(-2); }).join('').replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-');
    } }
  };
}
if (typeof module !== 'undefined') module.exports = createGoogleStandIn;
