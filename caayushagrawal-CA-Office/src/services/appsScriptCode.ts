export const APPS_SCRIPT_CODE = `/**
 * CA Office — Google Apps Script Backend (Code.gs)
 * Execute as: Me
 * Who has access: Anyone
 */

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(10000);
    var data = JSON.parse(e.postData.contents);
    var action = data.action;
    var payload = data.payload;
    
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    if (!ss) {
      return ContentService.createTextOutput(JSON.stringify({success: false, error: "No active spreadsheet found. Please bind this script to a Google Sheet."}))
        .setMimeType(ContentService.MimeType.JSON);
    }
    
    // Sanitize input to prevent formula / CSV injection
    function sanitize(val) {
      if (typeof val === 'string' && (val.startsWith('=') || val.startsWith('+') || val.startsWith('-') || val.startsWith('@'))) {
        return "'" + val;
      }
      return val;
    }

    if (action === 'SYNC_ALL') {
      // Return all data from sheets or store
      var result = getAllDataFromSheets(ss);
      return ContentService.createTextOutput(JSON.stringify({success: true, data: result}))
        .setMimeType(ContentService.MimeType.JSON);
    }
    
    if (action === 'SAVE_RECORD') {
      var sheetName = payload.sheetName;
      var record = payload.record;
      var sheet = ss.getSheetByName(sheetName) || ss.insertSheet(sheetName);
      
      // If header is empty, add header
      if (sheet.getLastRow() === 0) {
        var keys = Object.keys(record);
        sheet.appendRow(keys);
      }
      
      var headers = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
      var row = headers.map(function(h) { return sanitize(record[h] !== undefined ? record[h] : ''); });
      sheet.appendRow(row);
      
      return ContentService.createTextOutput(JSON.stringify({success: true}))
        .setMimeType(ContentService.MimeType.JSON);
    }

    return ContentService.createTextOutput(JSON.stringify({success: false, error: "Unknown action"}))
      .setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({success: false, error: err.toString()}))
      .setMimeType(ContentService.MimeType.JSON);
  } finally {
    lock.releaseLock();
  }
}

function doGet(e) {
  return ContentService.createTextOutput("CA Office Apps Script Web App is running successfully.")
    .setMimeType(ContentService.MimeType.TEXT);
}

function getAllDataFromSheets(ss) {
  var sheets = ss.getSheets();
  var allData = {};
  sheets.forEach(function(sheet) {
    var name = sheet.getName();
    var rows = sheet.getDataRange().getValues();
    if (rows.length > 1) {
      var headers = rows[0];
      var data = rows.slice(1).map(function(r) {
        var obj = {};
        headers.forEach(function(h, i) {
          obj[h] = r[i];
        });
        return obj;
      });
      allData[name] = data;
    } else {
      allData[name] = [];
    }
  });
  return allData;
}
`;

export const APPSSCRIPT_JSON = `{
  "timeZone": "Asia/Kolkata",
  "dependencies": {},
  "webapp": {
    "executeAs": "USER_DEPLOYING",
    "access": "ANYONE"
  },
  "exceptionLogging": "STACKDRIVER"
};
`;
