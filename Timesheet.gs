/**
 * File: Timesheet.gs
 * Daily timesheet entries: Draft -> Submitted -> Approved / Rejected (locked once approved).
 */

/** Holiday name for a date, or '' */
function holidayOn_(date) {
  var h = readAll_('Holidays').filter(function (x) { return x.Date === date; })[0];
  return h ? h.Name : '';
}

/** Approved (or pending) leave covering a date for a user */
function leaveOn_(userId, date, statuses) {
  statuses = statuses || ['Approved'];
  return readAll_('Leaves').filter(function (l) {
    return l.UserID === userId && statuses.indexOf(l.Status) >= 0 && l.FromDate <= date && l.ToDate >= date;
  })[0] || null;
}

function getDay_(u, p) {
  var date = p.date || today_();
  if (!isDate_(date)) throw new Error('Invalid date.');
  var userId = String(p.userId || u.UserID).toUpperCase();
  if (userId !== u.UserID && visibleUserIds_(u).indexOf(userId) < 0) throw new Error('Not allowed.');
  var projects = {};
  readAll_('Projects').forEach(function (x) { projects[x.ProjectID] = x; });
  var codes = {};
  readAll_('NCCodes').forEach(function (c) { codes[c.Code] = c.Name; });
  var entries = readAll_('Timesheets').filter(function (t) { return t.UserID === userId && t.Date === date; })
    .map(function (t) {
      var pr = projects[t.ProjectID];
      t.Label = t.Type === 'NC' ? (codes[t.ProjectID] || t.ProjectID) : (pr ? pr.ClientCode + ' – ' + (pr.Description || SERVICES[pr.Service]) : t.ProjectID);
      return t;
    });
  var total = entries.reduce(function (s, t) { return s + (t.Status === 'Rejected' ? 0 : t.Hours); }, 0);
  var leave = leaveOn_(userId, date, ['Approved', 'Pending']);
  return {
    date: date, userId: userId, entries: entries, total: round2_(total),
    holiday: holidayOn_(date), leave: leave ? { Type: leave.Type, Status: leave.Status } : null,
    editable: canEditDate_(date), isSunday: dow_(date) === 7
  };
}

function canEditDate_(date) {
  var today = today_();
  if (date > today) return false;
  return diffDays_(date, today) <= settingNum_('BACKDATE_DAYS');
}

function saveEntry_(u, r) {
  if (!fillsTimesheet_(u)) throw new Error('Your account is set up as not filling timesheets. Ask an admin to change "Fills timesheet" if this is wrong.');
  return withLock_(function () {
    var existing = r.EntryID ? findBy_('Timesheets', r.EntryID) : null;
    if (r.EntryID && !existing) throw new Error('Entry not found.');
    if (existing) {
      if (existing.UserID !== u.UserID) throw new Error('You can only edit your own entries.');
      if (['Draft', 'Rejected'].indexOf(existing.Status) < 0) throw new Error('Submitted or approved entries cannot be edited.');
    }
    var date = existing ? existing.Date : r.Date;
    if (!isDate_(date)) throw new Error('Invalid date.');
    var today = today_();
    if (date > today) throw new Error('You cannot enter time for a future date.');
    // Rejected entries may be corrected even after the back-dating window.
    if (!(existing && existing.Status === 'Rejected') && diffDays_(date, today) > settingNum_('BACKDATE_DAYS')) {
      throw new Error('Time can only be entered up to ' + settingNum_('BACKDATE_DAYS') + ' days back. Ask your manager/admin.');
    }
    var leave = leaveOn_(u.UserID, date, ['Approved']);
    if (leave) throw new Error('You are on approved leave (' + leave.Type + ') on this date.');

    var hours = Number(r.Hours);
    if (!(hours > 0)) throw new Error('Hours must be more than zero.');
    if (Math.round(hours * 4) !== hours * 4) throw new Error('Hours must be in steps of 0.25 (15 minutes).');
    var task = String(r.Task || '').trim();
    if (task.length < 3) throw new Error('Please describe the task (e.g. "Vouching – purchases Q2").');
    if (task.length > 500) throw new Error('Task note is too long (max 500 characters).');

    var pid = String(r.ProjectID || '').trim();
    var type;
    var code = findBy_('NCCodes', pid);
    if (code) {
      if (code.Active === 'N') throw new Error('This non-chargeable code is inactive.');
      type = 'NC';
    } else {
      var pr = findBy_('Projects', pid);
      if (!pr) throw new Error('Select a project or non-chargeable code.');
      if (pr.Status === 'Closed') throw new Error('Project ' + pid + ' is closed.');
      if (!isAssigned_(pr, u.UserID)) throw new Error('You are not assigned to project ' + pid + '.');
      type = 'CH';
    }

    var dayTotal = readAll_('Timesheets').filter(function (t) {
      return t.UserID === u.UserID && t.Date === date && t.Status !== 'Rejected' && t.EntryID !== r.EntryID;
    }).reduce(function (s, t) { return s + t.Hours; }, 0);
    var max = settingNum_('MAX_HOURS_DAY') || 16;
    if (dayTotal + hours > max) throw new Error('Total for the day would be ' + (dayTotal + hours) + ' hours. Maximum allowed is ' + max + '.');

    var now = nowStr_();
    if (existing) {
      update_('Timesheets', existing.EntryID, { ProjectID: pid, Type: type, Hours: hours, Task: task, Status: 'Draft', UpdatedAt: now }, u.UserID);
      return { EntryID: existing.EntryID, dayTotal: dayTotal + hours };
    }
    var id = nextId_('TS', 7);
    insert_('Timesheets', {
      EntryID: id, UserID: u.UserID, Date: date, ProjectID: pid, Type: type, Hours: hours, Task: task,
      Status: 'Draft', ApprovedBy: '', ApprovedAt: '', Comment: '', CreatedAt: now, UpdatedAt: now
    }, u.UserID);
    return { EntryID: id, dayTotal: dayTotal + hours };
  });
}

function deleteEntry_(u, p) {
  return withLock_(function () {
    var e = findBy_('Timesheets', p.EntryID);
    if (!e) throw new Error('Entry not found.');
    if (e.UserID !== u.UserID) throw new Error('You can only delete your own entries.');
    if (['Draft', 'Rejected'].indexOf(e.Status) < 0) throw new Error('Submitted or approved entries cannot be deleted.');
    remove_('Timesheets', e.EntryID, u.UserID);
    return true;
  });
}

/** Submit all Draft / Rejected entries of a date. Partners with no one above them are auto-approved. */
function submitDay_(u, p) {
  return withLock_(function () {
    var date = p.date;
    var list = readAll_('Timesheets').filter(function (t) {
      return t.UserID === u.UserID && t.Date === date && (t.Status === 'Draft' || t.Status === 'Rejected');
    });
    if (!list.length) throw new Error('Nothing to submit for ' + date + '.');
    var auto = isAdmin_(u) && !u.ReportsTo;
    var now = nowStr_();
    list.forEach(function (t) {
      var ch = auto ? { Status: 'Approved', ApprovedBy: u.UserID, ApprovedAt: now, UpdatedAt: now }
                    : { Status: 'Submitted', UpdatedAt: now };
      update_('Timesheets', t.EntryID, ch, u.UserID);
    });
    return { count: list.length, status: auto ? 'Approved' : 'Submitted' };
  });
}

/** History for the logged-in user (or a team member for managers) */
function myEntries_(u, p) {
  var userId = String(p.userId || u.UserID).toUpperCase();
  if (userId !== u.UserID && visibleUserIds_(u).indexOf(userId) < 0) throw new Error('Not allowed.');
  var to = p.to || today_(), from = p.from || addDays_(to, -6);
  var rows = readAll_('Timesheets').filter(function (t) { return t.UserID === userId && t.Date >= from && t.Date <= to; });
  var byDate = {};
  dateRange_(from, to).forEach(function (d) { byDate[d] = { date: d, hours: 0, entries: 0, statuses: {}, holiday: holidayOn_(d), leave: '' }; });
  rows.forEach(function (t) {
    var b = byDate[t.Date]; if (!b) return;
    if (t.Status !== 'Rejected') b.hours += t.Hours;
    b.entries++;
    b.statuses[t.Status] = (b.statuses[t.Status] || 0) + 1;
  });
  Object.keys(byDate).forEach(function (d) { var l = leaveOn_(userId, d, ['Approved']); if (l) byDate[d].leave = l.Type; byDate[d].hours = round2_(byDate[d].hours); });
  return { from: from, to: to, days: Object.keys(byDate).sort().map(function (d) { return byDate[d]; }), rows: rows };
}

/** Everything awaiting this approver: timesheets (grouped by person+date), OPE claims, leave. */
function pendingApprovals_(u) {
  var users = {};
  readAll_('Users').forEach(function (x) { users[x.UserID] = x; });
  var projects = {};
  readAll_('Projects').forEach(function (x) { projects[x.ProjectID] = x; });
  var codes = {};
  readAll_('NCCodes').forEach(function (c) { codes[c.Code] = c.Name; });
  var groups = {};
  readAll_('Timesheets').forEach(function (t) {
    if (t.Status !== 'Submitted' || !canApprove_(u, t.UserID)) return;
    var k = t.UserID + '|' + t.Date;
    if (!groups[k]) groups[k] = { key: k, UserID: t.UserID, Name: (users[t.UserID] || {}).Name || t.UserID, Date: t.Date, hours: 0, entries: [] };
    groups[k].hours += t.Hours;
    var pr = projects[t.ProjectID];
    t.Label = t.Type === 'NC' ? (codes[t.ProjectID] || t.ProjectID) : pr ? pr.ClientCode + ' – ' + (pr.Description || SERVICES[pr.Service]) : t.ProjectID;
    groups[k].entries.push(t);
  });
  var ts = Object.keys(groups).map(function (k) { groups[k].hours = round2_(groups[k].hours); return groups[k]; })
    .sort(function (a, b) { return a.Date < b.Date ? -1 : a.Date > b.Date ? 1 : (a.Name < b.Name ? -1 : 1); });
  var claims = readAll_('OPE').filter(function (c) { return c.Status === 'Claimed' && canApprove_(u, c.UserID); })
    .map(function (c) { c.Name = (users[c.UserID] || {}).Name || c.UserID; return c; });
  var leaves = readAll_('Leaves').filter(function (l) { return l.Status === 'Pending' && canApprove_(u, l.UserID); })
    .map(function (l) { l.Name = (users[l.UserID] || {}).Name || l.UserID; return l; });
  return { timesheets: ts, claims: claims, leaves: leaves };
}

/** Approve or reject entries. p = {entryIds:[], action:'Approve'|'Reject', comment} */
function decideEntries_(u, p) {
  if (['Approve', 'Reject'].indexOf(p.action) < 0) throw new Error('Invalid action.');
  if (p.action === 'Reject' && !String(p.comment || '').trim()) throw new Error('Please give a reason when rejecting.');
  return withLock_(function () {
    var now = nowStr_(), n = 0;
    (p.entryIds || []).forEach(function (id) {
      var t = findBy_('Timesheets', id);
      if (!t || t.Status !== 'Submitted') return;
      if (!canApprove_(u, t.UserID)) throw new Error('You cannot approve entries of ' + t.UserID + '.');
      update_('Timesheets', id, {
        Status: p.action === 'Approve' ? 'Approved' : 'Rejected', ApprovedBy: u.UserID, ApprovedAt: now,
        Comment: String(p.comment || '').trim(), UpdatedAt: now
      }, u.UserID);
      n++;
    });
    return { count: n };
  });
}
