/**
 * File: Ope.gs
 * Out-of-pocket expense claims: Claimed -> Approved (manager) -> Reimbursed (admin).
 * Bills / receipts are stored in Drive under <Root>/OPE/<Project ID>/.
 */

function rootFolder_() {
  var id = setting_('ROOT_FOLDER_ID');
  if (id) { try { return DriveApp.getFolderById(id); } catch (e) {} }
  var f = DriveApp.createFolder(setting_('FIRM_NAME') + ' – Time Tracker Files');
  saveSetting_('ROOT_FOLDER_ID', f.getId(), 'system');
  return f;
}

function subFolder_(parent, name) {
  var it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}

function listClaims_(u, f) {
  f = f || {};
  var ids = f.mine ? [u.UserID] : visibleUserIds_(u);
  var users = {};
  readAll_('Users').forEach(function (x) { users[x.UserID] = x.Name; });
  return readAll_('OPE').filter(function (c) {
    if (ids.indexOf(c.UserID) < 0) return false;
    if (f.status && c.Status !== f.status) return false;
    if (f.projectId && c.ProjectID !== f.projectId) return false;
    if (f.from && c.Date < f.from) return false;
    if (f.to && c.Date > f.to) return false;
    return true;
  }).map(function (c) { c.Name = users[c.UserID] || c.UserID; return c; })
    .sort(function (a, b) { return a.Date > b.Date ? -1 : 1; });
}

/**
 * Create / edit a claim. r.file (optional) = {name, mimeType, data(base64)}.
 */
function saveClaim_(u, r) {
  var maxMb = settingNum_('MAX_RECEIPT_MB') || 5;
  if (r.file && r.file.data) {
    var approxBytes = r.file.data.length * 0.75;
    if (approxBytes > maxMb * 1024 * 1024) throw new Error('Receipt is larger than ' + maxMb + ' MB.');
    if (!/^(image\/|application\/pdf)/.test(r.file.mimeType || '')) throw new Error('Upload a PDF or an image (JPG/PNG).');
  }
  return withLock_(function () {
    var ex = r.ClaimID ? findBy_('OPE', r.ClaimID) : null;
    if (r.ClaimID && !ex) throw new Error('Claim not found.');
    if (ex && ex.UserID !== u.UserID) throw new Error('You can only edit your own claims.');
    if (ex && ex.Status !== 'Claimed' && ex.Status !== 'Rejected') throw new Error('Approved claims cannot be edited.');
    if (!isDate_(r.Date)) throw new Error('Enter the expense date.');
    if (r.Date > today_()) throw new Error('Expense date cannot be in the future.');
    var pr = findBy_('Projects', r.ProjectID);
    if (!pr) throw new Error('Select a project.');
    if (!isAssigned_(pr, u.UserID)) throw new Error('You are not assigned to project ' + r.ProjectID + '.');
    if (OPE_CATEGORIES.indexOf(r.Category) < 0) throw new Error('Select a category.');
    var amt = Number(r.Amount);
    if (!(amt > 0)) throw new Error('Amount must be more than zero.');
    if (!String(r.Description || '').trim()) throw new Error('Description is required.');

    var url = ex ? ex.ReceiptURL : '';
    var id = ex ? ex.ClaimID : nextId_('OPE', 6);
    if (r.file && r.file.data) {
      var folder = subFolder_(subFolder_(rootFolder_(), 'OPE'), pr.ProjectID);
      var ext = (String(r.file.name || '').match(/\.[A-Za-z0-9]{2,5}$/) || [''])[0];
      var blob = Utilities.newBlob(Utilities.base64Decode(r.file.data), r.file.mimeType, id + '_' + u.UserID + ext);
      url = folder.createFile(blob).getUrl();
    }
    var rec = {
      ClaimID: id, UserID: u.UserID, Date: r.Date, ProjectID: pr.ProjectID, Category: r.Category, Amount: round2_(amt),
      Description: String(r.Description).trim(), Recoverable: r.Recoverable === 'Y' ? 'Y' : 'N', ReceiptURL: url,
      Status: 'Claimed', ApprovedBy: '', ApprovedAt: '', ReimbursedOn: '', ReimbRef: '', Comment: ex ? ex.Comment : '', CreatedAt: ex ? ex.CreatedAt : nowStr_()
    };
    if (ex) update_('OPE', id, rec, u.UserID); else insert_('OPE', rec, u.UserID);
    return rec;
  });
}

function deleteClaim_(u, p) {
  return withLock_(function () {
    var c = findBy_('OPE', p.ClaimID);
    if (!c) throw new Error('Claim not found.');
    if (c.UserID !== u.UserID) throw new Error('You can only delete your own claims.');
    if (c.Status !== 'Claimed' && c.Status !== 'Rejected') throw new Error('Approved claims cannot be deleted.');
    remove_('OPE', c.ClaimID, u.UserID);
    return true;
  });
}

function decideClaims_(u, p) {
  if (['Approve', 'Reject'].indexOf(p.action) < 0) throw new Error('Invalid action.');
  if (p.action === 'Reject' && !String(p.comment || '').trim()) throw new Error('Please give a reason when rejecting.');
  return withLock_(function () {
    var n = 0, now = nowStr_();
    (p.ids || []).forEach(function (id) {
      var c = findBy_('OPE', id);
      if (!c || c.Status !== 'Claimed') return;
      if (!canApprove_(u, c.UserID)) throw new Error('You cannot approve claims of ' + c.UserID + '.');
      update_('OPE', id, { Status: p.action === 'Approve' ? 'Approved' : 'Rejected', ApprovedBy: u.UserID, ApprovedAt: now, Comment: String(p.comment || '').trim() }, u.UserID);
      n++;
    });
    return { count: n };
  });
}

function reimburseClaims_(u, p) {
  if (!isDate_(p.date)) throw new Error('Enter the reimbursement date.');
  return withLock_(function () {
    var n = 0;
    (p.ids || []).forEach(function (id) {
      var c = findBy_('OPE', id);
      if (!c || c.Status !== 'Approved') return;
      update_('OPE', id, { Status: 'Reimbursed', ReimbursedOn: p.date, ReimbRef: String(p.ref || '').trim() }, u.UserID);
      n++;
    });
    return { count: n };
  });
}
