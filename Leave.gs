/**
 * File: Leave.gs
 * Leave requests (Pending -> Approved / Rejected / Cancelled) and the monthly attendance view.
 */

/** Working days in a range: excludes Sundays and firm holidays. */
function leaveDays_(from, to) {
  var hol = {};
  readAll_('Holidays').forEach(function (h) { hol[h.Date] = 1; });
  return dateRange_(from, to).filter(function (d) { return dow_(d) !== 7 && !hol[d]; }).length;
}

function listLeaves_(u, f) {
  f = f || {};
  var ids = f.mine ? [u.UserID] : visibleUserIds_(u);
  var users = {};
  readAll_('Users').forEach(function (x) { users[x.UserID] = x.Name; });
  return readAll_('Leaves').filter(function (l) {
    return ids.indexOf(l.UserID) >= 0 && (!f.status || l.Status === f.status) && (!f.year || l.FromDate.slice(0, 4) === String(f.year));
  }).map(function (l) { l.Name = users[l.UserID] || l.UserID; return l; })
    .sort(function (a, b) { return a.FromDate > b.FromDate ? -1 : 1; });
}

function applyLeave_(u, r) {
  if (LEAVE_TYPES.indexOf(r.Type) < 0) throw new Error('Select a leave type.');
  if (!isDate_(r.FromDate) || !isDate_(r.ToDate)) throw new Error('Enter valid dates.');
  if (r.ToDate < r.FromDate) throw new Error('"To" date is before "From" date.');
  if (diffDays_(r.FromDate, r.ToDate) > 90) throw new Error('A single request cannot exceed 90 days.');
  if (!String(r.Reason || '').trim()) throw new Error('Please give a reason.');
  return withLock_(function () {
    var clash = readAll_('Leaves').filter(function (l) {
      return l.UserID === u.UserID && (l.Status === 'Pending' || l.Status === 'Approved') && !(l.ToDate < r.FromDate || l.FromDate > r.ToDate);
    })[0];
    if (clash) throw new Error('Overlaps with your existing leave ' + clash.LeaveID + ' (' + clash.FromDate + ' to ' + clash.ToDate + ').');
    var days = leaveDays_(r.FromDate, r.ToDate);
    if (!days) throw new Error('The selected dates are all Sundays/holidays.');
    var auto = isAdmin_(u) && !u.ReportsTo;
    var rec = {
      LeaveID: nextId_('LV', 5), UserID: u.UserID, Type: r.Type, FromDate: r.FromDate, ToDate: r.ToDate, Days: days,
      Reason: String(r.Reason).trim(), Status: auto ? 'Approved' : 'Pending', ApprovedBy: auto ? u.UserID : '', Comment: '', CreatedAt: nowStr_()
    };
    insert_('Leaves', rec, u.UserID);
    return rec;
  });
}

function cancelLeave_(u, p) {
  return withLock_(function () {
    var l = findBy_('Leaves', p.LeaveID);
    if (!l) throw new Error('Leave not found.');
    if (l.UserID !== u.UserID && !isAdmin_(u)) throw new Error('You can only cancel your own leave.');
    if (l.Status === 'Approved' && !isAdmin_(u) && l.FromDate <= today_()) throw new Error('Leave already started. Ask the admin to cancel it.');
    if (['Pending', 'Approved'].indexOf(l.Status) < 0) throw new Error('This leave cannot be cancelled.');
    update_('Leaves', l.LeaveID, { Status: 'Cancelled' }, u.UserID);
    return true;
  });
}

function decideLeaves_(u, p) {
  if (['Approve', 'Reject'].indexOf(p.action) < 0) throw new Error('Invalid action.');
  if (p.action === 'Reject' && !String(p.comment || '').trim()) throw new Error('Please give a reason when rejecting.');
  return withLock_(function () {
    var n = 0;
    (p.ids || []).forEach(function (id) {
      var l = findBy_('Leaves', id);
      if (!l || l.Status !== 'Pending') return;
      if (!canApprove_(u, l.UserID)) throw new Error('You cannot approve leave of ' + l.UserID + '.');
      update_('Leaves', id, { Status: p.action === 'Approve' ? 'Approved' : 'Rejected', ApprovedBy: u.UserID, Comment: String(p.comment || '').trim() }, u.UserID);
      n++;
    });
    return { count: n };
  });
}

/**
 * Monthly attendance grid. Cell codes:
 *   number = hours logged (non-rejected), L:<type> = approved leave, H = holiday, S = Sunday, '' = missing
 */
function attendance_(u, p) {
  var month = p.month || today_().slice(0, 7);
  if (!/^\d{4}-\d{2}$/.test(month)) throw new Error('Invalid month.');
  var from = month + '-01';
  var to = addDays_(addDays_(from, 32).slice(0, 7) + '-01', -1);
  var today = today_();
  var ids = visibleUserIds_(u);
  if (p.userId) { if (ids.indexOf(p.userId) < 0) throw new Error('Not allowed.'); ids = [p.userId]; }
  var users = readAll_('Users').filter(function (x) { return ids.indexOf(x.UserID) >= 0 && x.Active === 'Y'; });
  var days = dateRange_(from, to);
  var hol = {};
  readAll_('Holidays').forEach(function (h) { hol[h.Date] = h.Name; });
  var hrs = {};
  readAll_('Timesheets').forEach(function (t) {
    if (t.Date < from || t.Date > to || t.Status === 'Rejected' || ids.indexOf(t.UserID) < 0) return;
    var k = t.UserID + '|' + t.Date;
    hrs[k] = (hrs[k] || 0) + t.Hours;
  });
  var leaves = readAll_('Leaves').filter(function (l) { return l.Status === 'Approved' && ids.indexOf(l.UserID) >= 0 && !(l.ToDate < from || l.FromDate > to); });
  var rows = users.map(function (x) {
    var joined = String(x.CreatedAt || '').slice(0, 10);
    var cells = days.map(function (d) {
      var k = x.UserID + '|' + d;
      if (hrs[k]) return round2_(hrs[k]);
      var lv = leaves.filter(function (l) { return l.UserID === x.UserID && l.FromDate <= d && l.ToDate >= d; })[0];
      if (lv) return 'L:' + lv.Type;
      if (hol[d]) return 'H';
      if (dow_(d) === 7) return 'S';
      return d > today || (joined && d < joined) ? '' : 'X';
    });
    var present = cells.filter(function (c) { return typeof c === 'number'; }).length;
    var leaveDays = cells.filter(function (c) { return String(c).indexOf('L:') === 0; }).length;
    var missing = cells.filter(function (c) { return c === 'X'; }).length;
    var total = cells.reduce(function (s, c) { return s + (typeof c === 'number' ? c : 0); }, 0);
    return { UserID: x.UserID, Name: x.Name, cells: cells, present: present, leave: leaveDays, missing: missing, hours: round2_(total) };
  });
  return { month: month, days: days, holidays: hol, rows: rows };
}
