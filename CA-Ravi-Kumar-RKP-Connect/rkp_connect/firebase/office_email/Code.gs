/**
 * RKP Connect: email the office for every new request (client_queries).
 *
 * Runs in Google Apps Script under admin@example.com (Owner of the
 * Firebase project rkp-connect). Every 5 minutes it reads new documents in
 * Firestore `client_queries` and sends one email per request to the office.
 * Nothing in the app changes and no password or key is stored anywhere:
 * the script uses its own Google sign-in to read Firestore.
 *
 * Setup: see README.md in this folder. Run `setup` once.
 */
const PROJECT_ID = 'rkp-connect';
const COLLECTION = 'client_queries';
const OFFICE_EMAIL = 'office.rkpoddar@gmail.com';
const BUCKET = 'rkp-connect.firebasestorage.app';
// Office Drive root in office.rkpoddar's Drive, shared with carkpoddar as
// Editor. ensureDriveLayout_ renames it "RKP Office" and creates client folders.
function driveFolderId_() {
  return PropertiesService.getScriptProperties().getProperty('DRIVE_FOLDER_ID') || 'YOUR_DRIVE_FOLDER_ID';
}

/** Run once with the office folder id (from its link: .../folders/<id>). */
function setDriveFolder(id) {
  id = id || 'PASTE_FOLDER_ID_HERE';
  DriveApp.getFolderById(id).getName(); // fails early if not shared with this account
  PropertiesService.getScriptProperties().setProperty('DRIVE_FOLDER_ID', id);
}

/**
 * Run this once after pasting a new version: starts both timers, makes sure
 * the two admins exist, numbers old requests. Safe to run again.
 */
function setupAll() {
  backfillRequestIds();
  setup();
  setupQueue();
}

/** Starts the 5-minute check for new requests and remembers "now" as the start. */
function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'checkNewRequests') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('checkNewRequests').timeBased().everyMinutes(5).create();
  const props = PropertiesService.getScriptProperties();
  if (!props.getProperty('lastCreatedAt')) props.setProperty('lastCreatedAt', new Date().toISOString());
  checkNewRequests();
}

/** Sends one test email to the office, to check that mail works. */
function sendTestEmail() {
  MailApp.sendEmail({
    to: OFFICE_EMAIL,
    subject: 'RKP Connect: test email',
    body: 'Email alerts for new RKP Connect requests are working.',
    htmlBody: '<div style="font-family:Arial,sans-serif;font-size:14px">' + brandHeader_() + '<p>Email alerts for new RKP Connect requests are working.</p></div>',
    name: 'RKP Connect',
  });
}

function checkNewRequests() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return;
  try {
    try { syncExistingClients_(false); } catch (e) { console.error('Existing clients sync: ' + e); }
    const props = PropertiesService.getScriptProperties();
    let last = props.getProperty('lastCreatedAt') || new Date().toISOString();
    const url = 'https://firestore.googleapis.com/v1/projects/' + PROJECT_ID + '/databases/(default)/documents:runQuery';
    const query = {
      structuredQuery: {
        from: [{ collectionId: COLLECTION }],
        where: { fieldFilter: { field: { fieldPath: 'createdAt' }, op: 'GREATER_THAN', value: { timestampValue: last } } },
        orderBy: [{ field: { fieldPath: 'createdAt' }, direction: 'ASCENDING' }],
        limit: 25,
      },
    };
    const res = UrlFetchApp.fetch(url, {
      method: 'post',
      contentType: 'application/json',
      payload: JSON.stringify(query),
      // X-Goog-User-Project bills the call to rkp-connect (where the
      // Firestore API is on), not to the script's own hidden project.
      headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Goog-User-Project': PROJECT_ID },
      muteHttpExceptions: true,
    });
    if (res.getResponseCode() !== 200) {
      console.error('Firestore query failed: ' + res.getResponseCode() + ' ' + res.getContentText().slice(0, 500));
      return;
    }
    const rows = JSON.parse(res.getContentText());
    rows.forEach(function (row) {
      if (!row.document) return;
      const doc = row.document;
      const id = doc.name.split('/').pop();
      if (props.getProperty('sent_' + id)) return;
      const f = doc.fields || {};
      // Phase 3: human request ID, first timeline entry, client notification.
      const reqId = val_(f, 'requestId') || nextRequestId_(val_(f, 'createdAt'));
      f.requestId = { stringValue: reqId };
      const driveUrl = copyAttachmentToDrive_(id, f);
      const extra = { requestId: reqId };
      if (driveUrl) extra.driveFileUrl = driveUrl;
      try {
        fsUpdate_('client_queries/' + id, extra, [{ status: 'new', at: val_(f, 'createdAt') || new Date().toISOString() }]);
      } catch (e) {
        console.error('Request ID update failed for ' + id + ': ' + e);
      }
      notifyClient_(val_(f, 'appUserId'), id, 'request_submitted', 'Request received: ' + reqId,
        'We have received your request "' + val_(f, 'subject') + '". Our team will get back to you soon.');
      sendRequestEmail_(id, f, driveUrl);
      try {
        pushOffice_(adminEmails_(), 'New request ' + reqId, val_(f, 'clientName') + ': ' + val_(f, 'subject'), id);
      } catch (e) {
        console.error('Admin push failed: ' + e);
      }
      props.setProperty('sent_' + id, '1');
      const created = val_(doc.fields || {}, 'createdAt');
      if (created && created > last) {
        last = created;
        props.setProperty('lastCreatedAt', last);
      }
    });
  } finally {
    lock.releaseLock();
  }
}

function val_(f, k) {
  const v = f[k];
  if (!v) return '';
  if (v.stringValue !== undefined) return v.stringValue;
  if (v.integerValue !== undefined) return String(v.integerValue);
  if (v.doubleValue !== undefined) return String(v.doubleValue);
  if (v.timestampValue !== undefined) return v.timestampValue;
  if (v.booleanValue !== undefined) return String(v.booleanValue);
  return '';
}

function esc_(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// Brand rule: firm name and "RKP Connect" in Bank Gothic (Copperplate Gothic
// where missing), green #0B5A2A / navy #0A3C78; "(Chartered Accountants)" in
// Calibri/Carlito Bold, navy #0A3C78.
const BRAND_FONT = "'Bank Gothic','BankGothic Md BT','BankGothic Lt BT','Copperplate Gothic Bold','Copperplate Gothic','Copperplate',Arial,sans-serif";

function brandHeader_() {
  return (
    '<div style="border-bottom:2px solid #F47B20;padding:0 0 10px;margin:0 0 14px">' +
    '<div style="font-family:' + BRAND_FONT + ';font-weight:bold;font-size:20px;letter-spacing:1px;color:#0B5A2A;white-space:nowrap">R K PODDAR &amp; ASSOCIATES</div>' +
    '<div style="font-family:Carlito,Calibri,Arial,sans-serif;font-weight:bold;font-size:15px;color:#0A3C78;margin-top:3px">(Chartered Accountants)</div>' +
    '<div style="font-family:' + BRAND_FONT + ';font-weight:bold;font-size:13px;letter-spacing:1px;margin-top:8px">' +
    '<span style="color:#0B5A2A">RKP</span> <span style="color:#0A3C78">CONNECT</span></div>' +
    '</div>'
  );
}

/** Folder-safe name: keeps Hindi and English letters, drops \ / : * ? " < > | */
function safeName_(t) {
  return String(t || '').replace(/[\\/:*?"<>|#%]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80);
}

function childFolder_(parent, name) {
  const it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}

/** Keep the shared office Drive tidy and preserve the old New Users folder. */
function ensureDriveLayout_() {
  const root = DriveApp.getFolderById(driveFolderId_());
  if (root.getName() !== 'RKP Office') root.setName('RKP Office');
  childFolder_(root, 'Existing Clients');
  let newClientsIt = root.getFoldersByName('New Clients');
  let newClients = newClientsIt.hasNext() ? newClientsIt.next() : null;
  const legacyIt = root.getFoldersByName('New Users');
  if (!newClients && legacyIt.hasNext()) {
    newClients = legacyIt.next();
    newClients.setName('New Clients');
  } else if (!newClients) {
    newClients = root.createFolder('New Clients');
  }
  while (legacyIt.hasNext()) mergeDriveFolder_(legacyIt.next(), newClients);
  return root;
}

/** Move the contents of a duplicate folder into its same-name destination. */
function mergeDriveFolder_(source, target) {
  const files = source.getFiles();
  while (files.hasNext()) files.next().moveTo(target);
  const folders = source.getFolders();
  while (folders.hasNext()) {
    const child = folders.next();
    const sameName = target.getFoldersByName(child.getName());
    if (sameName.hasNext()) mergeDriveFolder_(child, sameName.next());
    else child.moveTo(target);
  }
  source.setTrashed(true);
}

/** Rename the previous request-attachment folder and merge it if needed. */
function normalizeClientRequestFolder_(clientFolder) {
  const oldIt = clientFolder.getFoldersByName('Client Shared Files');
  const requestsIt = clientFolder.getFoldersByName('Requests');
  let requests = requestsIt.hasNext() ? requestsIt.next() : null;
  if (!requests && oldIt.hasNext()) {
    oldIt.next().setName('Requests');
    requests = clientFolder.getFoldersByName('Requests').next();
  } else if (!requests) {
    requests = clientFolder.createFolder('Requests');
  }
  while (oldIt.hasNext()) mergeDriveFolder_(oldIt.next(), requests);
  return requests;
}

/** Move a newly linked client's entire folder from New Clients to Existing Clients. */
function moveClientFolderToExisting_(c) {
  const root = DriveApp.getFolderById(driveFolderId_());
  const mobiles = {};
  [c.mobile, c.mobile2].forEach(function (v) {
    const mobile = String(v || '').replace(/\D/g, '').slice(-10);
    if (mobile) mobiles[mobile] = true;
  });
  const labels = Object.keys(mobiles).map(function (m) { return safeName_((c.name || 'Client') + ' ' + m); });
  if (!labels.length) labels.push(safeName_(c.name || 'Client'));
  const label = labels[0];
  const existingRoot = childFolder_(root, 'Existing Clients');
  const targetIt = existingRoot.getFoldersByName(label);
  let target = targetIt.hasNext() ? targetIt.next() : null;
  const parents = [root.getFoldersByName('New Clients')];
  const legacy = root.getFoldersByName('New Users');
  if (legacy.hasNext()) parents.push(legacy);
  parents.forEach(function (it) {
    if (!it.hasNext()) return;
    const parent = it.next();
    labels.forEach(function (sourceLabel) {
      const sourceIt = parent.getFoldersByName(sourceLabel);
      while (sourceIt.hasNext()) {
        const source = sourceIt.next();
        normalizeClientRequestFolder_(source);
        if (!target) target = existingRoot.createFolder(label);
        mergeDriveFolder_(source, target);
      }
    });
  });
  if (target) {
    normalizeClientRequestFolder_(target);
    if (String(c.driveFolderId || '') !== target.getId()) {
      try { fsUpdate_('clients/' + c._id, { driveFolderId: target.getId() }); } catch (e) {}
    }
  }
}

function isExistingClient_(uid) {
  if (!uid) return false;
  try {
    const u = docToObj_(api_('get', FS_URL + '/app_users/' + uid));
    return u.clientTier === 'existing';
  } catch (e) {
    return false;
  }
}

/**
 * Copies the request's files from Firebase Storage into the office Drive
 * (Ravi, 29 Nov 2026):
 *   RKP Office / Existing Clients / <Name> <mobile> / Requests / REQ-2026-0012 (29-11-2026) / files
 *   RKP Office / New Clients / <Name> <mobile> / Requests / ...
 * Returns the request folder's link, or '' when there are no files.
 */
function copyAttachmentToDrive_(id, f) {
  const rootId = driveFolderId_();
  let list = [];
  if (f.attachments) list = fromFs_(f.attachments) || [];
  if (!list.length && val_(f, 'attachmentStoragePath')) {
    list = [{ storagePath: val_(f, 'attachmentStoragePath'), fileName: val_(f, 'attachmentFileName'), contentType: val_(f, 'attachmentMimeType') }];
  }
  if (!list.length || !rootId) return '';
  try {
    const group = isExistingClient_(val_(f, 'appUserId')) ? 'Existing Clients' : 'New Clients';
    const client = safeName_((val_(f, 'clientName') || 'Client') + ' ' + val_(f, 'clientPhone').replace(/\D/g, '').slice(-10));
    const reqId = val_(f, 'requestId') || 'RKP-' + id.slice(0, 6).toUpperCase();
    const day = Utilities.formatDate(new Date(val_(f, 'createdAt') || new Date()), 'Asia/Kolkata', 'dd-MM-yyyy');
    const clientFolder = childFolder_(childFolder_(DriveApp.getFolderById(rootId), group), client);
    const folder = childFolder_(childFolder_(clientFolder, 'Requests'), reqId + ' (' + day + ')');
    let ok = 0;
    list.forEach(function (a) {
      if (!a || !a.storagePath) return;
      const url = 'https://storage.googleapis.com/storage/v1/b/' + BUCKET + '/o/' + encodeURIComponent(a.storagePath) + '?alt=media';
      const res = UrlFetchApp.fetch(url, {
        headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Goog-User-Project': PROJECT_ID },
        muteHttpExceptions: true,
      });
      if (res.getResponseCode() !== 200) {
        console.error('Storage download failed: ' + res.getResponseCode() + ' ' + res.getContentText().slice(0, 300));
        return;
      }
      const blob = res.getBlob().setName(safeName_(a.fileName || a.storagePath.split('/').pop()) || 'file');
      if (a.contentType) blob.setContentType(a.contentType);
      folder.createFile(blob);
      ok++;
    });
    try { fsUpdate_(COLLECTION + '/' + id, { driveFolderId: folder.getId() }); } catch (e) {}
    return ok ? folder.getUrl() : '';
  } catch (e) {
    console.error('Drive copy failed for ' + id + ': ' + e);
    return '';
  }
}

/**
 * RKP Desk task and client documents (Phase 4): copies new uploads from
 * Firebase Storage to the office Drive, into the same client folder as the
 * client's requests:
 *   RKP Office / Existing Clients / <Name> <mobile> / General Documents / <chosen folder> / file
 *   RKP Office / Existing Clients / <Name> <mobile> / <Task name> / <Period> / file
 * Sets driveStatus ('done' or 'failed') and driveUrl on the client_docs entry.
 */
function copyClientDocs_() {
  const rootId = driveFolderId_();
  if (!rootId) return;
  const docs = fsQuery_('', {
    from: [{ collectionId: 'client_docs' }],
    where: { fieldFilter: { field: { fieldPath: 'driveStatus' }, op: 'EQUAL', value: { stringValue: 'pending' } } },
    limit: 10,
  });
  const clients = {};
  docs.forEach(function (d) {
    try {
      let c = clients[d.clientId];
      if (!c) {
        c = clients[d.clientId] = docToObj_(api_('get', FS_URL + '/clients/' + d.clientId));
      }
      let clientFolder;
      if (c.driveFolderId) {
        try { clientFolder = DriveApp.getFolderById(c.driveFolderId); } catch (e) {}
      }
      if (!clientFolder) {
        const label = safeName_((c.name || d.clientName || 'Client') + ' ' + String(c.mobile || '').replace(/\D/g, '').slice(-10));
        clientFolder = childFolder_(childFolder_(DriveApp.getFolderById(rootId), 'Existing Clients'), label);
        try { fsUpdate_('clients/' + d.clientId, { driveFolderId: clientFolder.getId() }); } catch (e) {}
        c.driveFolderId = clientFolder.getId();
      }
      const folder = d.taskId
        ? childFolder_(childFolder_(clientFolder, safeName_(d.taskName || 'Task')), safeName_(d.taskPeriod || 'General'))
        : (d.folderName
          ? childFolder_(childFolder_(clientFolder, 'General Documents'), safeName_(d.folderName))
          : childFolder_(clientFolder, 'General Documents'));
      const url = 'https://storage.googleapis.com/storage/v1/b/' + BUCKET + '/o/' + encodeURIComponent(d.storagePath) + '?alt=media';
      const res = UrlFetchApp.fetch(url, {
        headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Goog-User-Project': PROJECT_ID },
        muteHttpExceptions: true,
      });
      if (res.getResponseCode() !== 200) {
        console.error('Client doc download failed: ' + res.getResponseCode() + ' ' + res.getContentText().slice(0, 300));
        fsUpdate_('client_docs/' + d._id, { driveStatus: 'failed' });
        return;
      }
      const blob = res.getBlob().setName(safeName_(d.name) || 'file');
      if (d.contentType) blob.setContentType(d.contentType);
      const file = folder.createFile(blob);
      fsUpdate_('client_docs/' + d._id, { driveStatus: 'done', driveUrl: file.getUrl(), driveFileId: file.getId() });
    } catch (e) {
      console.error('Client doc ' + d._id + ' failed: ' + e);
      try { fsUpdate_('client_docs/' + d._id, { driveStatus: 'failed' }); } catch (x) {}
    }
  });
}

/**
 * Automatic app linking (Ravi, 29 Nov 2026): an RKP Connect user whose
 * OTP-verified mobile equals the Mobile or Second mobile of active clients
 * is linked to ALL those clients (clients.linkedUids and client_links/{uid});
 * the app lets the user switch between them. Only the verified phone is used (app_users
 * .phone is checked against the login by the rules); never the email.
 * A link that Admin removed (clients.unlinkedUids) is never added again.
 * Runs every 10 minutes from processQueue.
 */
/** { clientId: client name } for client_links.names. */
function nameOf_(c) {
  const o = {};
  o[c._id] = String(c.name || '');
  return o;
}

function autoLinkClients_() {
  const m10 = function (v) {
    const d = String(v || '').replace(/\D/g, '');
    return d.length > 10 ? d.slice(-10) : d;
  };
  const clients = fsQuery_('', { from: [{ collectionId: 'clients' }] });
  try { syncLinkNames_(clients); } catch (e) { console.error('Link names: ' + e); }
  clients.forEach(function (c) {
    if ((c.linkedUids || []).length) {
      try { moveClientFolderToExisting_(c); } catch (e) { console.error('Drive client folder move ' + c._id + ': ' + e); }
    }
  });
  const byMobile = {};
  clients.forEach(function (c) {
    if (c.active === false) return;
    const nums = {};
    [c.mobile, c.mobile2].forEach(function (x) { const m = m10(x); if (m.length === 10) nums[m] = true; });
    Object.keys(nums).forEach(function (m) { (byMobile[m] = byMobile[m] || []).push(c); });
  });
  if (!Object.keys(byMobile).length) return;
  const users = fsQuery_('', { from: [{ collectionId: 'app_users' }] });
  let linked = 0;
  users.forEach(function (u) {
    const m = m10(u.phone);
    if (m.length !== 10) return;
    // Every client with this verified mobile (Ravi: one number can be on
    // several clients; the app lets the user switch between them).
    (byMobile[m] || []).forEach(function (c) {
      const uid = u._id;
      if ((c.linkedUids || []).indexOf(uid) >= 0 || (c.unlinkedUids || []).indexOf(uid) >= 0) return;
      api_('post', FS_URL + ':commit', {
        writes: [
          {
            update: { name: FS_ROOT + '/clients/' + c._id, fields: { allowLogin: toFs_(true) } },
            updateMask: { fieldPaths: ['allowLogin'] },
            updateTransforms: [
              { fieldPath: 'linkedUids', appendMissingElements: { values: [toFs_(uid)] } },
              { fieldPath: 'updatedAt', setToServerValue: 'REQUEST_TIME' },
            ],
            currentDocument: { exists: true },
          },
          {
            // names: shown in the client app (it cannot read client records).
            update: {
              name: FS_ROOT + '/client_links/' + uid,
              fields: { by: toFs_('auto: verified mobile'), names: toFs_(nameOf_(c)) },
            },
            updateMask: { fieldPaths: ['by', 'names.`' + c._id + '`'] },
            updateTransforms: [
              { fieldPath: 'clientIds', appendMissingElements: { values: [toFs_(c._id)] } },
              { fieldPath: 'updatedAt', setToServerValue: 'REQUEST_TIME' },
            ],
          },
        ],
      });
      c.linkedUids = (c.linkedUids || []).concat([uid]);
      linked++;
    });
  });
  clients.forEach(function (c) {
    if ((c.linkedUids || []).length) {
      try { moveClientFolderToExisting_(c); } catch (e) { console.error('Drive client folder move ' + c._id + ': ' + e); }
    }
  });
  if (linked) console.log('Auto-linked ' + linked + ' app user(s) to clients by verified mobile.');
}

/**
 * client_links/{uid}.names: the client name shown in RKP Connect for each
 * linked client (the app cannot read client records). Fills names missing
 * from older links and follows name changes made in Desk.
 */
function syncLinkNames_(clients) {
  const byId = {};
  clients.forEach(function (c) { byId[c._id] = c; });
  fsQuery_('', { from: [{ collectionId: 'client_links' }] }).forEach(function (l) {
    const names = l.names || {};
    const paths = [], fields = {};
    (l.clientIds || []).forEach(function (cid) {
      const c = byId[cid];
      if (!c || !c.name || names[cid] === c.name) return;
      paths.push('names.`' + cid + '`');
      fields[cid] = c.name;
    });
    if (!paths.length) return;
    api_('post', FS_URL + ':commit', {
      writes: [{
        update: { name: FS_ROOT + '/client_links/' + l._id, fields: { names: toFs_(fields) } },
        updateMask: { fieldPaths: paths },
        currentDocument: { exists: true },
      }],
    });
  });
}

/**
 * Client portal (Phase 4): copies what a client may see into portal_tasks
 * and portal_docs, which RKP Connect reads (see firestore.rules). Never
 * copied: fees, internal notes, staff names, checklist, history.
 *  - portal_tasks/{taskId}: tasks with clientVisible != false.
 *  - portal_docs/{clientId}__{folder}__{file}: client_docs the office marked
 *    "client can see" (the id also unlocks the file in Storage rules).
 * Runs every minute from processQueue; picks up changes by updatedAt.
 */
function syncPortal_() {
  syncChanged_('tasks', 'portal_tasks_cursor', function (t) {
    const name = FS_ROOT + '/portal_tasks/' + t._id;
    if (t.clientVisible === false || !t.clientId) return { delete: name };
    const d = function (v) { return v ? new Date(v) : null; };
    return {
      update: {
        name: name,
        fields: toFs_({
          clientId: t.clientId,
          clientName: t.clientName || '',
          name: t.title || t.serviceName || 'Task',
          serviceName: t.serviceName || '',
          periodLabel: t.periodLabel || '',
          fy: t.fy || '',
          status: t.clientStatus || 'assigned',
          note: t.clientNote || '',
          createdOn: d(t.createdOn),
          dueDate: d(t.dueDate),
          completedDate: d(t.completedDate),
          updatedAt: d(t.updatedAt),
        }).mapValue.fields,
      },
    };
  });
  syncChanged_('client_docs', 'portal_docs_cursor', function (x) {
    const parts = String(x.storagePath || '').split('/');
    if (parts.length !== 4 || parts[0] !== 'client_docs') return null;
    const name = FS_ROOT + '/portal_docs/' + parts[1] + '__' + parts[2] + '__' + parts[3];
    if (x.clientVisible !== true) return { delete: name };
    return {
      update: {
        name: name,
        fields: toFs_({
          clientId: x.clientId,
          taskId: x.taskId || '',
          taskName: x.taskName || '',
          taskPeriod: x.taskPeriod || '',
          folderName: x.folderName || '',
          name: x.name || parts[3],
          size: Number(x.size || 0),
          contentType: x.contentType || '',
          storagePath: x.storagePath,
          createdAt: x.createdAt ? new Date(x.createdAt) : null,
        }).mapValue.fields,
      },
    };
  });
}

/**
 * Reads [collection] documents changed since the saved cursor (updatedAt,
 * then document name), turns each into a write with [toWrite] and commits.
 */
function syncChanged_(collection, cursorKey, toWrite) {
  const props = PropertiesService.getScriptProperties();
  const cur = JSON.parse(props.getProperty(cursorKey) || 'null');
  const q = {
    from: [{ collectionId: collection }],
    orderBy: [
      { field: { fieldPath: 'updatedAt' }, direction: 'ASCENDING' },
      { field: { fieldPath: '__name__' }, direction: 'ASCENDING' },
    ],
    limit: 300,
  };
  if (cur) q.startAt = { values: [{ timestampValue: cur.ts }, { referenceValue: cur.name }], before: false };
  const rows = api_('post', FS_URL + ':runQuery', { structuredQuery: q }).filter(function (r) { return r.document; });
  if (!rows.length) return;
  const writes = [];
  rows.forEach(function (r) {
    const w = toWrite(docToObj_(r.document));
    if (w) writes.push(w);
  });
  for (let i = 0; i < writes.length; i += 200) {
    api_('post', FS_URL + ':commit', { writes: writes.slice(i, i + 200) });
  }
  const last = rows[rows.length - 1].document;
  props.setProperty(cursorKey, JSON.stringify({ ts: last.fields.updatedAt.timestampValue, name: last.name }));
}

/** Run once by hand to copy everything again (e.g. after a rules change). */
function resetPortalSync() {
  const props = PropertiesService.getScriptProperties();
  props.deleteProperty('portal_tasks_cursor');
  props.deleteProperty('portal_docs_cursor');
  syncPortal_();
}

function sendRequestEmail_(id, f, driveUrl) {
  const name = val_(f, 'clientName') || 'Client';
  const phone = val_(f, 'clientPhone');
  const email = val_(f, 'clientEmail');
  const service = val_(f, 'serviceTitle');
  const subject = val_(f, 'subject');
  const shortId = val_(f, 'requestId') || 'RKP-' + id.slice(0, 6).toUpperCase();
  const created = val_(f, 'createdAt');
  const when = created
    ? Utilities.formatDate(new Date(created), 'Asia/Kolkata', 'dd MMM yyyy, hh:mm a')
    : '';
  const rows = [
    ['Request ID', shortId],
    ['Received', when],
    ['Name', name],
    ['Mobile', phone],
    ['Email', email || '-'],
    ['Service', service],
    ['Subject', subject],
    ['Preferred contact', val_(f, 'preferredContact')],
    ['Priority', val_(f, 'priority')],
    ['Attachment', val_(f, 'attachmentFileName') || 'None'],
    ['Source', val_(f, 'source')],
  ];
  const table = rows
    .map(function (r) {
      return '<tr><td style="padding:4px 12px 4px 0;color:#5F6D87">' + esc_(r[0]) + '</td><td style="padding:4px 0"><b>' + esc_(r[1]) + '</b></td></tr>';
    })
    .join('');
  const consoleUrl =
    'https://console.firebase.google.com/project/' + PROJECT_ID + '/firestore/databases/-default-/data/~2F' + COLLECTION + '~2F' + id;
  const html =
    '<div style="font-family:Arial,sans-serif;font-size:14px;color:#182649">' +
    brandHeader_() +
    '<h3 style="color:#182649;margin:0 0 12px">New request from the app</h3>' +
    '<table>' + table + '</table>' +
    '<p style="margin:14px 0 4px;color:#5F6D87">Message</p>' +
    '<div style="white-space:pre-wrap;background:#EAF2FB;padding:12px;border-radius:8px">' + esc_(val_(f, 'message')) + '</div>' +
    (phone ? '<p><a href="tel:' + esc_(phone) + '">Call ' + esc_(phone) + '</a> &nbsp; <a href="https://wa.me/' + esc_(phone.replace(/\D/g, '')) + '">WhatsApp</a></p>' : '') +
    (driveUrl ? '<p><a href="' + esc_(driveUrl) + '">Open attachment in Drive</a></p>' : '') +
    '<p><a href="' + consoleUrl + '">Open in Firebase</a></p>' +
    '</div>';
  // Gmail cannot send "from" the client's own address, so the sender name
  // shows the client and Reply goes straight to the client's email.
  // A plain-text copy next to the HTML helps Gmail trust the mail (less spam).
  const text =
    'New request from the RKP Connect app\n\n' +
    rows.map(function (r) { return r[0] + ': ' + r[1]; }).join('\n') +
    '\n\nMessage:\n' + val_(f, 'message') + '\n' +
    (driveUrl ? '\nAttachment in Drive: ' + driveUrl + '\n' : '');
  const mail = {
    to: OFFICE_EMAIL,
    body: text,
    subject: 'New request ' + shortId + ' from ' + name + (phone ? ' (' + phone + ')' : '') + ': ' + (service ? service + ' - ' : '') + subject,
    htmlBody: html,
    name: (name + ' via RKP Connect').replace(/["<>]/g, '').slice(0, 70),
  };
  if (/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) mail.replyTo = email;
  MailApp.sendEmail(mail);
}

// ===================================================================
// Phase 3: request tracking (IDs, timeline, client notifications, push)
// ===================================================================

const FS_ROOT = 'projects/' + PROJECT_ID + '/databases/(default)/documents';
const FS_URL = 'https://firestore.googleapis.com/v1/' + FS_ROOT;

/** Client-facing text for each status the office can set. */
const STATUS_INFO = {
  new: { label: 'New' },
  assigned: { label: 'Assigned', type: 'request_assigned', title: 'Request assigned', body: 'Your request {id} is now with our team member.' },
  under_review: { label: 'Under Review', type: 'request_update', title: 'Request under review', body: 'Our team is reviewing your request {id}.' },
  awaiting_document: { label: 'Awaiting Document', type: 'document_requested', title: 'Document needed', body: 'Please share the documents asked for in request {id}.' },
  approved_reply_sent: { label: 'Reply Sent', type: 'reply_sent', title: 'New reply from our office', body: 'Our office has replied to your request {id}. Tap to read.' },
  closed: { label: 'Closed', type: 'request_closed', title: 'Request closed', body: 'Your request {id} has been closed. Thank you for choosing us.' },
};

function api_(method, url, payload) {
  const opt = {
    method: method,
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Goog-User-Project': PROJECT_ID },
    muteHttpExceptions: true,
  };
  if (payload !== undefined) {
    opt.contentType = 'application/json';
    opt.payload = JSON.stringify(payload);
  }
  const res = UrlFetchApp.fetch(url, opt);
  const code = res.getResponseCode();
  const text = res.getContentText();
  if (code >= 300) throw new Error(method + ' ' + url.split('?')[0].slice(-80) + ' -> ' + code + ' ' + text.slice(0, 300));
  return text ? JSON.parse(text) : {};
}

function toFs_(v) {
  if (v === null || v === undefined) return { nullValue: null };
  if (v instanceof Date) return { timestampValue: v.toISOString() };
  if (typeof v === 'boolean') return { booleanValue: v };
  if (typeof v === 'number') return Number.isInteger(v) ? { integerValue: String(v) } : { doubleValue: v };
  if (Array.isArray(v)) return { arrayValue: { values: v.map(toFs_) } };
  if (typeof v === 'object') {
    const fields = {};
    Object.keys(v).forEach(function (k) { fields[k] = toFs_(v[k]); });
    return { mapValue: { fields: fields } };
  }
  return { stringValue: String(v) };
}

function fromFs_(v) {
  if (!v) return null;
  if (v.mapValue) {
    const o = {};
    const f = v.mapValue.fields || {};
    Object.keys(f).forEach(function (k) { o[k] = fromFs_(f[k]); });
    return o;
  }
  if (v.arrayValue) return (v.arrayValue.values || []).map(fromFs_);
  if (v.integerValue !== undefined) return Number(v.integerValue);
  if (v.doubleValue !== undefined) return v.doubleValue;
  if (v.booleanValue !== undefined) return v.booleanValue;
  if (v.timestampValue !== undefined) return v.timestampValue;
  if (v.stringValue !== undefined) return v.stringValue;
  return null;
}

function docToObj_(doc) {
  const o = { _id: doc.name.split('/').pop() };
  const f = doc.fields || {};
  Object.keys(f).forEach(function (k) { o[k] = fromFs_(f[k]); });
  return o;
}

/**
 * Sets [fields] on an existing document, appends [history] items to
 * statusHistory and stamps updatedAt with the server time.
 */
function fsUpdate_(path, fields, history) {
  const names = Object.keys(fields);
  const fsFields = {};
  names.forEach(function (k) { fsFields[k] = toFs_(fields[k]); });
  const transforms = [{ fieldPath: 'updatedAt', setToServerValue: 'REQUEST_TIME' }];
  if (history && history.length) {
    transforms.push({ fieldPath: 'statusHistory', appendMissingElements: { values: history.map(toFs_) } });
  }
  api_('post', FS_URL + ':commit', {
    writes: [{
      update: { name: FS_ROOT + '/' + path, fields: fsFields },
      updateMask: { fieldPaths: names },
      updateTransforms: transforms,
      currentDocument: { exists: true },
    }],
  });
}

function fsCreate_(collectionPath, fields) {
  const fsFields = {};
  Object.keys(fields).forEach(function (k) { fsFields[k] = toFs_(fields[k]); });
  return api_('post', FS_URL + '/' + collectionPath, { fields: fsFields });
}

function fsQuery_(parentPath, structuredQuery) {
  const url = FS_URL + (parentPath ? '/' + parentPath : '') + ':runQuery';
  const rows = api_('post', url, { structuredQuery: structuredQuery });
  return rows.filter(function (r) { return r.document; }).map(function (r) { return docToObj_(r.document); });
}

/** REQ-2026-0001, numbered per calendar year (India time). */
function nextRequestId_(createdIso) {
  const year = Utilities.formatDate(createdIso ? new Date(createdIso) : new Date(), 'Asia/Kolkata', 'yyyy');
  const props = PropertiesService.getScriptProperties();
  const key = 'reqSeq_' + year;
  const n = Number(props.getProperty(key) || '0') + 1;
  props.setProperty(key, String(n));
  return 'REQ-' + year + '-' + ('000' + n).slice(-4);
}

/** In-app notification (user_notifications) plus a push to the client's phones. */
function notifyClient_(uid, requestDocId, type, title, body) {
  if (!uid) return;
  try {
    fsCreate_('user_notifications', {
      uid: uid, type: type, title: title, body: body, requestId: requestDocId, isRead: false, createdAt: new Date(),
    });
  } catch (e) {
    console.error('Notification failed: ' + e);
  }
  try {
    sendPush_(uid, requestDocId, type, title, body);
  } catch (e) {
    console.error('Push failed: ' + e);
  }
}

function sendPush_(uid, requestDocId, type, title, body) {
  const devices = fsQuery_('', {
    from: [{ collectionId: 'user_devices' }],
    where: { fieldFilter: { field: { fieldPath: 'uid' }, op: 'EQUAL', value: { stringValue: uid } } },
    limit: 10,
  });
  devices.forEach(function (d) {
    if (!d.fcmToken) return;
    const res = UrlFetchApp.fetch('https://fcm.googleapis.com/v1/projects/' + PROJECT_ID + '/messages:send', {
      method: 'post',
      contentType: 'application/json',
      headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
      muteHttpExceptions: true,
      payload: JSON.stringify({
        message: {
          token: d.fcmToken,
          notification: { title: title, body: body },
          data: { type: type, requestId: requestDocId },
          android: { priority: 'high', notification: { channel_id: 'rkp_updates' } },
        },
      }),
    });
    const code = res.getResponseCode();
    if (code === 404 || (code === 400 && /UNREGISTERED|registration-token-not-registered/.test(res.getContentText()))) {
      try { api_('delete', FS_URL + '/user_devices/' + encodeURIComponent(d._id)); } catch (e) {}
    } else if (code >= 300) {
      console.error('FCM ' + code + ' ' + res.getContentText().slice(0, 300));
    }
  });
}

/**
 * Office action: change a request's status, with an optional note for the
 * client. Adds a timeline entry, and notifies the client (push + in-app).
 */
function setRequestStatus_(docId, status, note) {
  const info = STATUS_INFO[status];
  if (!info) throw new Error('Unknown status ' + status);
  const r = getRequest_(docId);
  const entry = { status: status, at: new Date().toISOString() };
  if (note) entry.note = String(note).slice(0, 500);
  fsUpdate_('client_queries/' + docId, { status: status }, [entry]);
  if (info.type) {
    const id = r.requestId || 'RKP-' + docId.slice(0, 6).toUpperCase();
    notifyClient_(r.appUserId, docId, info.type, info.title, note ? String(note).slice(0, 180) : info.body.replace('{id}', id));
  }
}

/** Office action: an approved reply the client can read in Request Detail. */
function sendReply_(docId, text) {
  text = String(text || '').trim();
  if (text.length < 2) throw new Error('Reply is empty');
  const r = getRequest_(docId);
  fsCreate_('client_queries/' + docId + '/replies', {
    body: text.slice(0, 4000), status: 'approved', authorLabel: 'R K Poddar & Associates', createdAt: new Date(),
  });
  const now = new Date().toISOString();
  fsUpdate_('client_queries/' + docId, { status: 'approved_reply_sent', latestReplyStatus: 'approved' }, [{ status: 'approved_reply_sent', at: now }]);
  const id = r.requestId || 'RKP-' + docId.slice(0, 6).toUpperCase();
  notifyClient_(r.appUserId, docId, 'reply_sent', 'New reply on ' + id, text.length > 150 ? text.slice(0, 147) + '...' : text);
}

function getRequest_(docId) {
  return docToObj_(api_('get', FS_URL + '/client_queries/' + docId));
}

/**
 * Run once: gives every old request a REQ- number (oldest first) and a first
 * timeline entry. Sends nothing to clients.
 */
function backfillRequestIds() {
  const all = fsQuery_('', {
    from: [{ collectionId: COLLECTION }],
    orderBy: [{ field: { fieldPath: 'createdAt' }, direction: 'ASCENDING' }],
    limit: 500,
  });
  all.forEach(function (r) {
    if (r.requestId) return;
    const reqId = nextRequestId_(r.createdAt);
    fsUpdate_('client_queries/' + r._id, { requestId: reqId }, [{ status: 'new', at: r.createdAt || new Date().toISOString() }]);
  });
}

// ===================================================================
// Office app queue (RKP Connect Office, web + Android).
// The office app writes small jobs to `push_queue`; this runs every minute:
// client notifications + push (+ reply email), staff/admin push, and the
// full delete of a request (data, attachment, Drive copy).
// ===================================================================

/** Run once (or again after changes): starts the 1-minute queue check. */
function setupQueue() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'processQueue') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('processQueue').timeBased().everyMinutes(1).create();
  ensureAdmins_();
  processQueue();
}

/** Admins (Ravi's rule): carkpoddar and office.rkpoddar. */
function ensureAdmins_() {
  ['admin@example.com', OFFICE_EMAIL].forEach(function (email) {
    let cur = null;
    try { cur = docToObj_(api_('get', FS_URL + '/office_users/' + encodeURIComponent(email))); } catch (e) {}
    if (cur && cur.role === 'admin' && cur.active === true) return;
    const fields = { email: email, role: 'admin', active: true, displayName: (cur && cur.displayName) || (email === OFFICE_EMAIL ? 'Office' : 'CA Ravi Kumar') };
    const fsFields = {};
    Object.keys(fields).forEach(function (k) { fsFields[k] = toFs_(fields[k]); });
    api_('patch', FS_URL + '/office_users/' + encodeURIComponent(email) + '?' +
      Object.keys(fields).map(function (k) { return 'updateMask.fieldPaths=' + k; }).join('&'), { fields: fsFields });
  });
}

function processQueue() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(5000)) return;
  try {
    try { ensureDriveLayout_(); } catch (e) { console.error('Drive layout: ' + e); }
    // Keep carkpoddar and office as active Admins (checked every 15 min).
    const cache = CacheService.getScriptCache();
    if (!cache.get('admins_ok')) {
      try { ensureAdmins_(); cache.put('admins_ok', '1', 900); } catch (e) { console.error('ensureAdmins_: ' + e); }
    }
    const jobs = fsQuery_('', { from: [{ collectionId: 'push_queue' }], limit: 30 });
    jobs.forEach(function (j) {
      try {
        runJob_(j);
      } catch (e) {
        console.error('Job ' + j._id + ' failed: ' + e);
      }
      try { api_('delete', FS_URL + '/push_queue/' + j._id); } catch (e) {}
    });
    checkFollowUps_();
    try { copyClientDocs_(); } catch (e) { console.error('Client docs: ' + e); }
    try { syncPortal_(); } catch (e) { console.error('Client portal: ' + e); }
    if (!cache.get('autolink_ok')) {
      try { autoLinkClients_(); cache.put('autolink_ok', '1', 600); } catch (e) { console.error('Auto link: ' + e); }
    }
    try { dailyUpkeep_(); } catch (e) { console.error('Upkeep: ' + e); }
  } finally {
    lock.releaseLock();
  }
}

/**
 * Client wrote again on a request in RKP Connect (followUpPending = true):
 * push the admins and the assigned staff, email the office, clear the flag.
 */
function checkFollowUps_() {
  const rows = fsQuery_('', {
    from: [{ collectionId: COLLECTION }],
    where: { fieldFilter: { field: { fieldPath: 'followUpPending' }, op: 'EQUAL', value: { booleanValue: true } } },
    limit: 20,
  });
  rows.forEach(function (q) {
    try {
      const reqId = q.requestId || q._id;
      const name = q.clientName || 'Client';
      const msg = String(q.lastClientMessage || '');
      const to = adminEmails_();
      if (q.assignedTo && to.indexOf(q.assignedTo) < 0) to.push(q.assignedTo);
      pushOffice_(to, 'Client message on ' + reqId, name + ': ' + msg.slice(0, 140), q._id);
      const mail = {
        to: OFFICE_EMAIL,
        subject: 'Client message on ' + reqId + ': ' + (q.subject || ''),
        name: name + ' via RKP Connect',
        body: name + ' (' + (q.clientPhone || '') + ') wrote again on ' + reqId + ' (' + (q.subject || '') + '):\n\n' + msg +
          '\n\nOpen RKP Desk: https://rkp-connect.web.app',
      };
      if (q.clientEmail) mail.replyTo = q.clientEmail;
      MailApp.sendEmail(mail);
    } catch (e) {
      console.error('Follow-up ' + q._id + ' failed: ' + e);
    }
    fsUpdate_(COLLECTION + '/' + q._id, { followUpPending: false });
  });
}

function runJob_(j) {
  if (j.kind === 'client') {
    notifyClient_(j.uid, j.requestDocId, j.type, j.title, j.body);
    if (j.emailReply && j.requestDocId) sendReplyEmail_(j.requestDocId, j.replyText || j.body);
  } else if (j.kind === 'office') {
    pushOffice_([j.email], j.title, j.body, j.requestDocId);
  } else if (j.kind === 'admins') {
    pushOffice_(adminEmails_(), j.title, j.body, j.requestDocId);
  } else if (j.kind === 'delete_request') {
    deleteRequestFully_(j.requestDocId);
  }
}

function adminEmails_() {
  return fsQuery_('', {
    from: [{ collectionId: 'office_users' }],
    where: { fieldFilter: { field: { fieldPath: 'role' }, op: 'EQUAL', value: { stringValue: 'admin' } } },
    limit: 20,
  }).filter(function (u) { return u.active === true; }).map(function (u) { return u._id; });
}

/** Push to office users' phones (office Android app tokens). */
function pushOffice_(emails, title, body, requestDocId) {
  emails.forEach(function (email) {
    if (!email) return;
    let u;
    try { u = docToObj_(api_('get', FS_URL + '/office_users/' + encodeURIComponent(email))); } catch (e) { return; }
    (u.fcmTokens || []).forEach(function (token) {
      const res = UrlFetchApp.fetch('https://fcm.googleapis.com/v1/projects/' + PROJECT_ID + '/messages:send', {
        method: 'post',
        contentType: 'application/json',
        headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
        muteHttpExceptions: true,
        payload: JSON.stringify({
          message: {
            token: token,
            notification: { title: title, body: body },
            data: { requestId: requestDocId || '' },
            android: { priority: 'high', notification: { channel_id: 'office_updates' } },
          },
        }),
      });
      if (res.getResponseCode() >= 300) console.error('Office FCM ' + res.getResponseCode() + ' ' + res.getContentText().slice(0, 200));
    });
  });
}

/** Emails an approved reply to the client (when they gave an email). */
function sendReplyEmail_(docId, text) {
  const r = getRequest_(docId);
  const email = r.clientEmail || '';
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return;
  const id = r.requestId || 'RKP-' + docId.slice(0, 6).toUpperCase();
  const html =
    '<div style="font-family:Arial,sans-serif;font-size:14px;color:#182649">' + brandHeader_() +
    '<p>Dear ' + esc_(r.clientName || 'Client') + ',</p>' +
    '<p>Our reply to your request <b>' + esc_(id) + '</b> (' + esc_(r.subject || '') + '):</p>' +
    '<div style="white-space:pre-wrap;background:#E1F3E7;padding:12px;border-radius:8px">' + esc_(text) + '</div>' +
    '<p>You can also read this in the RKP Connect app under My Requests. For any question, just reply to this email or call +91 72773 15403.</p>' +
    '<p>Regards,<br>R K Poddar &amp; Associates<br>(Chartered Accountants)</p></div>';
  MailApp.sendEmail({
    to: email,
    subject: 'Reply to your request ' + id + ': ' + (r.subject || ''),
    body: 'Dear ' + (r.clientName || 'Client') + ',\n\nOur reply to your request ' + id + ':\n\n' + text +
      '\n\nYou can also read this in the RKP Connect app under My Requests.\n\nRegards,\nR K Poddar & Associates\n(Chartered Accountants)\n',
    htmlBody: html,
    name: 'R K Poddar & Associates',
    replyTo: OFFICE_EMAIL,
  });
}

/** Deletes a request completely: Drive copy, Storage file, replies, drafts, notifications, the request. */
function attachmentPaths_(r) {
  const paths = [];
  (r.attachments || []).forEach(function (a) { if (a && a.storagePath) paths.push(a.storagePath); });
  if (r.attachmentStoragePath && paths.indexOf(r.attachmentStoragePath) < 0) paths.push(r.attachmentStoragePath);
  return paths;
}

/** Removes the request's files from Firebase Storage and frees the client's quota. */
function removeStorageFiles_(r) {
  attachmentPaths_(r).forEach(function (p) {
    try { api_('delete', 'https://storage.googleapis.com/storage/v1/b/' + BUCKET + '/o/' + encodeURIComponent(p)); } catch (e) { console.error('Storage delete: ' + e); }
  });
  const bytes = Number(r.attachmentTotalBytes || r.attachmentSizeBytes || 0);
  if (bytes > 0 && r.appUserId) {
    try {
      const l = docToObj_(api_('get', FS_URL + '/client_limits/' + r.appUserId));
      fsUpdate_('client_limits/' + r.appUserId, { totalBytes: Math.max(0, Number(l.totalBytes || 0) - bytes) });
    } catch (e) {}
  }
}

function trashDrive_(r) {
  const ids = [];
  if (r.driveFolderId) ids.push(r.driveFolderId);
  else if (r.driveFileUrl) {
    const m = String(r.driveFileUrl).match(/[-\w]{25,}/);
    if (m) ids.push(m[0]);
  }
  ids.forEach(function (fid) {
    try { DriveApp.getFolderById(fid).setTrashed(true); return; } catch (e) {}
    try { DriveApp.getFileById(fid).setTrashed(true); } catch (e) { console.error('Drive trash: ' + e); }
  });
}

function deleteRequestFully_(docId) {
  if (!docId) return;
  let r;
  try { r = getRequest_(docId); } catch (e) { return; }
  trashDrive_(r);
  removeStorageFiles_(r);
  ['replies', 'reply_drafts', 'client_messages'].forEach(function (sub) {
    fsQuery_('client_queries/' + docId, { from: [{ collectionId: sub }], limit: 200 }).forEach(function (d) {
      try { api_('delete', FS_URL + '/client_queries/' + docId + '/' + sub + '/' + d._id); } catch (e) {}
    });
  });
  fsQuery_('', {
    from: [{ collectionId: 'user_notifications' }],
    where: { fieldFilter: { field: { fieldPath: 'requestId' }, op: 'EQUAL', value: { stringValue: docId } } },
    limit: 200,
  }).forEach(function (n) {
    try { api_('delete', FS_URL + '/user_notifications/' + n._id); } catch (e) {}
  });
  api_('delete', FS_URL + '/client_queries/' + docId);
}

// ===================================================================
// Existing clients (Ravi, 29 Nov 2026): the office keeps a Google Sheet
// "RKP Connect - Existing Clients" (Name, Mobile, Email, PAN, Type, Staff
// Email, Notes). Any app user whose mobile is in the sheet becomes an
// "existing client": higher limits, files in "Existing Clients".
// ===================================================================
const EXISTING_SHEET_ID = 'YOUR_EXISTING_CLIENTS_SHEET_ID';

function existingSheetId_() {
  return PropertiesService.getScriptProperties().getProperty('EXISTING_SHEET_ID') || EXISTING_SHEET_ID;
}

function mobile10_(v) {
  return String(v || '').replace(/\D/g, '').slice(-10);
}

/** Reads the sheet (CSV export) into { mobile10: {name, email, ...} }. */
function readExistingSheet_() {
  const id = existingSheetId_();
  const res = UrlFetchApp.fetch('https://docs.google.com/spreadsheets/d/' + id + '/export?format=csv', {
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true,
  });
  if (res.getResponseCode() !== 200) throw new Error('Sheet read failed: ' + res.getResponseCode());
  const rows = Utilities.parseCsv(res.getContentText());
  const head = (rows.shift() || []).map(function (h) { return String(h).trim().toLowerCase(); });
  const col = function (name) { return head.findIndex(function (h) { return h.indexOf(name) === 0; }); };
  const iName = col('name'), iMob = col('mobile'), iMail = col('email'), iPan = col('pan'), iType = col('type'), iStaff = col('staff');
  const out = {};
  rows.forEach(function (r) {
    const m = mobile10_(r[iMob]);
    if (m.length !== 10) return;
    out[m] = {
      name: String(r[iName] || '').trim(),
      email: iMail >= 0 ? String(r[iMail] || '').trim() : '',
      pan: iPan >= 0 ? String(r[iPan] || '').trim().toUpperCase() : '',
      type: iType >= 0 ? String(r[iType] || '').trim() : '',
      staffEmail: iStaff >= 0 ? String(r[iStaff] || '').trim().toLowerCase() : '',
    };
  });
  return out;
}

/**
 * Every 5 minutes (from checkNewRequests): when the sheet changed, or new app
 * users signed up, mark matching users existing (and unmark users removed
 * from the sheet, if the sheet marked them).
 */
function syncExistingClients_(force) {
  const props = PropertiesService.getScriptProperties();
  const id = existingSheetId_();
  if (!id || id === 'PASTE_SHEET_ID') return;
  const updated = DriveApp.getFileById(id).getLastUpdated().toISOString();
  const lastUsers = props.getProperty('existingUsersCheckedAt') || '1970-01-01T00:00:00Z';
  const newUsers = fsQuery_('', {
    from: [{ collectionId: 'app_users' }],
    where: { fieldFilter: { field: { fieldPath: 'createdAt' }, op: 'GREATER_THAN', value: { timestampValue: lastUsers } } },
    limit: 200,
  });
  const sheetChanged = force || props.getProperty('existingSheetAt') !== updated;
  if (!sheetChanged && !newUsers.length) return;
  const list = readExistingSheet_();
  const users = sheetChanged ? fsQuery_('', { from: [{ collectionId: 'app_users' }], limit: 2000 }) : newUsers;
  let marked = 0;
  users.forEach(function (u) {
    const m = mobile10_(u.phone);
    const isListed = !!list[m];
    if (isListed && u.clientTier !== 'existing') {
      fsUpdate_('app_users/' + u._id, { clientTier: 'existing', clientTierBy: 'sheet', clientTierAt: new Date() });
      marked++;
    } else if (!isListed && u.clientTier === 'existing' && u.clientTierBy === 'sheet' && sheetChanged) {
      fsUpdate_('app_users/' + u._id, { clientTier: 'normal', clientTierBy: 'sheet', clientTierAt: new Date() });
    }
  });
  if (sheetChanged) {
    props.setProperty('existingSheetAt', updated);
    try {
      fsUpdate_('app_settings/usage', { existingClientsInSheet: Object.keys(list).length, existingSyncAt: new Date() });
    } catch (e) {
      fsCreateWithId_('app_settings', 'usage', { existingClientsInSheet: Object.keys(list).length, existingSyncAt: new Date() });
    }
  }
  const latest = newUsers.reduce(function (a, u) { return u.createdAt && u.createdAt > a ? u.createdAt : a; }, lastUsers);
  props.setProperty('existingUsersCheckedAt', typeof latest === 'string' ? latest : new Date(latest).toISOString());
  if (marked) console.log('Marked ' + marked + ' existing client(s).');
}

function fsCreateWithId_(collection, id, fields) {
  const fsFields = {};
  Object.keys(fields).forEach(function (k) { fsFields[k] = toFs_(fields[k]); });
  return api_('post', FS_URL + '/' + collection + '?documentId=' + encodeURIComponent(id), { fields: fsFields });
}

/** Run by hand after setting up the sheet: syncs everyone now. */
function syncExistingClientsNow() {
  syncExistingClients_(true);
}

// ===================================================================
// Daily upkeep (from processQueue, once a day): storage usage for RKP Desk,
// and removal of files of requests closed more than N months ago
// (app_settings/limits.retentionMonths, default 12; 0 = never).
// ===================================================================
function dailyUpkeep_() {
  const props = PropertiesService.getScriptProperties();
  const today = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd');
  if (props.getProperty('upkeepDay') === today) return;
  props.setProperty('upkeepDay', today);
  let settings = {};
  try { settings = docToObj_(api_('get', FS_URL + '/app_settings/limits')); } catch (e) {}
  const months = settings.retentionMonths === undefined ? 12 : Number(settings.retentionMonths);
  if (months > 0) {
    const cutoff = new Date();
    cutoff.setMonth(cutoff.getMonth() - months);
    fsQuery_('', {
      from: [{ collectionId: COLLECTION }],
      where: { fieldFilter: { field: { fieldPath: 'status' }, op: 'EQUAL', value: { stringValue: 'closed' } } },
      limit: 300,
    }).forEach(function (r) {
      if (r.filesRemoved || !r.updatedAt || new Date(r.updatedAt) > cutoff) return;
      if (!attachmentPaths_(r).length) return;
      removeStorageFiles_(r);
      if (settings.retentionDrive === true) trashDrive_(r);
      fsUpdate_(COLLECTION + '/' + r._id, { filesRemoved: true, filesRemovedAt: new Date() });
    });
  }
  // Storage usage: Firebase Storage request files + Drive.
  let bytes = 0, files = 0, token = '';
  do {
    const res = api_('get', 'https://storage.googleapis.com/storage/v1/b/' + BUCKET + '/o?prefix=query_attachments/&fields=nextPageToken,items(size)' + (token ? '&pageToken=' + token : ''));
    (res.items || []).forEach(function (i) { bytes += Number(i.size || 0); files++; });
    token = res.nextPageToken || '';
  } while (token);
  const usage = { storageBytes: bytes, storageFiles: files, at: new Date() };
  try {
    // Office Drive folder "RKP Office" (all levels).
    const walk = function (folder) {
      let b = 0, n = 0;
      const fi = folder.getFiles();
      while (fi.hasNext()) { b += fi.next().getSize(); n++; }
      const di = folder.getFolders();
      while (di.hasNext()) { const r = walk(di.next()); b += r.b; n += r.n; }
      return { b: b, n: n };
    };
    const d = walk(DriveApp.getFolderById(driveFolderId_()));
    usage.driveBytes = d.b;
    usage.driveFiles = d.n;
  } catch (e) { console.error('Drive size: ' + e); }
  try { fsUpdate_('app_settings/usage', usage); } catch (e) { fsCreateWithId_('app_settings', 'usage', usage); }
}

// ===================================================================
// RKP Desk web: publish a build (zip in Drive) to Firebase Hosting,
// https://rkp-connect.web.app. Run deployDeskWeb() after a new build zip.
// ===================================================================
const DESK_WEB_ZIP_ID = '168REytDGlprHQtv1UaDk0SQXu6E1RY9s,1-Z4O0Y1Ge1A18x1ImzEQH-m_j_4I6Cz5'; // STABLE site (v1.0.10). PMS builds go to TEST_ZIPS (deployDeskTest).
const HOSTING = 'https://firebasehosting.googleapis.com/v1beta1/sites/' + PROJECT_ID;

function deployDeskWeb(zipId) {
  // DESK_WEB_ZIP_ID may list several zips (comma separated): a big build is
  // uploaded in parts and joined here.
  const blobs = [];
  String(zipId || DESK_WEB_ZIP_ID).split(',').forEach(function (id) {
    Utilities.unzip(DriveApp.getFileById(id.trim()).getBlob().setContentType('application/zip')).forEach(function (b) { blobs.push(b); });
  });
  const files = {};
  const byHash = {};
  blobs.forEach(function (b) {
    const name = b.getName();
    if (!name || /\/$/.test(name)) return;
    const gz = Utilities.gzip(b).getBytes();
    const hash = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, gz)
      .map(function (x) { return ('0' + (x & 0xff).toString(16)).slice(-2); }).join('');
    files['/' + name.replace(/^\.?\//, '')] = hash;
    byHash[hash] = gz;
  });
  const version = api_('post', HOSTING + '/versions', {
    config: {
      rewrites: [{ glob: '**', path: '/index.html' }],
      headers: [{ glob: '**/*.@(js|json|html)', headers: { 'Cache-Control': 'no-cache' } }],
    },
  });
  const pop = api_('post', 'https://firebasehosting.googleapis.com/v1beta1/' + version.name + ':populateFiles', { files: files });
  (pop.uploadRequiredHashes || []).forEach(function (h) {
    const res = UrlFetchApp.fetch(pop.uploadUrl + '/' + h, {
      method: 'post',
      contentType: 'application/octet-stream',
      payload: byHash[h],
      headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Goog-User-Project': PROJECT_ID },
      muteHttpExceptions: true,
    });
    if (res.getResponseCode() >= 300) throw new Error('Upload failed ' + res.getResponseCode() + ' ' + res.getContentText().slice(0, 200));
  });
  api_('patch', 'https://firebasehosting.googleapis.com/v1beta1/' + version.name + '?update_mask=status', { status: 'FINALIZED' });
  const rel = api_('post', HOSTING + '/releases?versionName=' + encodeURIComponent(version.name), { message: 'RKP Desk web' });
  console.log('Released ' + Object.keys(files).length + ' files: ' + rel.name + ' -> https://' + PROJECT_ID + '.web.app');
}
