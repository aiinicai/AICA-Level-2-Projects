/**
 * File: Notify.gs
 * Scheduled emails (time-driven triggers) with daily-quota awareness:
 *  - 7 PM  : "timesheet not filled" reminders (individual or manager digests)
 *  - Mon 10 AM : weekly defaulters summary to each manager
 *  - 9 AM  : budget (amber/red) and deadline alerts to responsible partners
 * EMAIL_MODE: AUTO (individual if quota allows, else digests) | INDIVIDUAL | DIGEST | OFF
 */

function firm_() { return setting_('FIRM_NAME') || 'Demo CA Firm'; }
function appUrl_() {
  var u = setting_('APP_URL');
  if (!u) { try { u = ScriptApp.getService().getUrl(); } catch (e) {} }
  return u || '';
}

function esc_(s) {
  return String(s === null || s === undefined ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function mailHtml_(title, body) {
  var url = appUrl_();
  return '<div style="font-family:Arial,sans-serif;max-width:640px;color:#222">' +
    '<div style="background:#1F3A5F;color:#fff;padding:12px 16px;font-size:16px;font-weight:bold">' + esc_(firm_()) + '</div>' +
    '<div style="padding:16px;border:1px solid #e3e7ee;border-top:0">' +
    '<h3 style="margin:0 0 12px;color:#1F3A5F">' + esc_(title) + '</h3>' + body +
    (url ? '<p style="margin-top:18px"><a href="' + esc_(url) + '" style="background:#C8102E;color:#fff;padding:8px 14px;text-decoration:none;border-radius:4px">Open Time Tracker</a></p>' : '') +
    '<p style="color:#888;font-size:11px;margin-top:18px">Automated message from the office time tracker. Please do not reply.</p></div></div>';
}

function table_(cols, rows) {
  return '<table style="border-collapse:collapse;width:100%;font-size:13px"><tr>' +
    cols.map(function (c) { return '<th style="text-align:left;background:#f1f4f8;padding:6px;border:1px solid #e3e7ee">' + esc_(c) + '</th>'; }).join('') + '</tr>' +
    rows.map(function (r) { return '<tr>' + r.map(function (v) { return '<td style="padding:6px;border:1px solid #e3e7ee">' + esc_(v) + '</td>'; }).join('') + '</tr>'; }).join('') +
    '</table>';
}

var _SENT = 0;
function send_(to, subject, html) {
  if (!to) return false;
  try {
    MailApp.sendEmail({ to: to, subject: subject, htmlBody: html, name: firm_() });
    _SENT++;
    return true;
  } catch (e) {
    console.error('Mail to ' + to + ' failed: ' + e.message);
    return false;
  }
}

function quota_() { try { return MailApp.getRemainingDailyQuota(); } catch (e) { return 0; } }

/** Decide whether to send individual mails or digests for n individual recipients. */
function mode_(nIndividual) {
  var m = String(setting_('EMAIL_MODE') || 'AUTO').toUpperCase();
  if (m === 'OFF') return 'OFF';
  if (m === 'INDIVIDUAL' || m === 'DIGEST') return m;
  return quota_() >= nIndividual + 25 ? 'INDIVIDUAL' : 'DIGEST';   // keep 25 for alerts
}

function systemUser_() { return { UserID: 'system', Role: ROLES.ADMIN, Name: 'System' }; }
function admins_() { return readAll_('Users').filter(function (u) { return u.Role === ROLES.ADMIN && u.Active === 'Y' && u.Email; }); }

/* ---------- 7 PM daily reminder ---------- */
function dailyReminderJob(e) {
  guardJob_(e);
  var today = today_();
  var days = String(setting_('REMINDER_DAYS') || '1,2,3,4,5').split(',').map(Number);
  if (days.indexOf(dow_(today)) < 0 || holidayOn_(today)) return 'Skipped (not a reminder day)';
  var list = defaulters_(systemUser_(), today);
  if (!list.length) return 'No defaulters';
  var mode = mode_(list.filter(function (d) { return d.Email; }).length);
  if (mode === 'OFF') return 'Email off';
  var users = {};
  readAll_('Users').forEach(function (u) { users[u.UserID] = u; });
  if (mode === 'INDIVIDUAL') {
    list.forEach(function (d) {
      send_(d.Email, 'Reminder: timesheet for ' + today + ' not submitted',
        mailHtml_('Timesheet pending – ' + today, '<p>Dear ' + esc_(d.Name) + ',</p><p>We have not received your timesheet for <b>' + today +
          '</b>. Please log your hours and task notes before you leave today.</p>'));
    });
  } else {
    // One digest per manager (or admins for people without a manager)
    var groups = {};
    list.forEach(function (d) {
      var boss = users[d.ReportsTo];
      var key = boss && boss.Email && boss.Active === 'Y' ? boss.UserID : '_ADMINS';
      (groups[key] = groups[key] || []).push(d);
    });
    Object.keys(groups).forEach(function (k) {
      var rows = groups[k].map(function (d) { return [d.UserID, d.Name, d.Designation]; });
      var html = mailHtml_('Timesheets not filled – ' + today, '<p>The following team members have not entered time today:</p>' + table_(['User ID', 'Name', 'Designation'], rows) +
        '<p>Please remind them. (Digest mode is used to stay within the daily email limit.)</p>');
      if (k === '_ADMINS') admins_().forEach(function (a) { send_(a.Email, 'Timesheet defaulters – ' + today, html); });
      else send_(users[k].Email, 'Your team: timesheet defaulters – ' + today, html);
    });
  }
  audit_('system', 'EMAIL', 'Notify', 'dailyReminder', mode + ' – ' + list.length + ' defaulters, ' + _SENT + ' emails');
  return mode + ': ' + _SENT + ' emails';
}

/* ---------- Monday 10 AM weekly summary ---------- */
function weeklyDigestJob(e) {
  guardJob_(e);
  var today = today_();
  var to = addDays_(today, -1), from = addDays_(today, -7);
  if (String(setting_('EMAIL_MODE')).toUpperCase() === 'OFF') return 'Email off';
  var users = readAll_('Users').filter(function (u) { return u.Active === 'Y'; });
  var managers = users.filter(function (u) { return (u.Role === ROLES.MANAGER || u.Role === ROLES.ADMIN) && u.Email; });
  managers.forEach(function (m) {
    var rep = staffReport_(m, { from: from, to: to });
    var team = rep.rows.filter(function (r) { return r[0] !== m.UserID; });
    if (!team.length) return;
    if (m.Role === ROLES.ADMIN) {
      // Partners: only their direct reports, to keep the mail short
      var direct = users.filter(function (u) { return u.ReportsTo === m.UserID; }).map(function (u) { return u.UserID; });
      team = team.filter(function (r) { return direct.indexOf(r[0]) >= 0; });
      if (!team.length) return;
    }
    var rows = team.map(function (r) { return [r[1], r[2], r[5], r[6] + '%', r[9]]; });
    var defaulters = team.filter(function (r) { return r[9] > 0; }).length;
    send_(m.Email, 'Weekly timesheet summary ' + from + ' to ' + to,
      mailHtml_('Weekly timesheet summary', '<p>Period: <b>' + from + '</b> to <b>' + to + '</b>. ' + defaulters + ' team member(s) have missing days.</p>' +
        table_(['Name', 'Designation', 'Total Hrs', 'Utilisation', 'Days Missing'], rows)));
  });
  audit_('system', 'EMAIL', 'Notify', 'weeklyDigest', _SENT + ' emails');
  return _SENT + ' emails';
}

/* ---------- 9 AM budget & deadline alerts ---------- */
function dailyAlertsJob(e) {
  guardJob_(e);
  if (String(setting_('EMAIL_MODE')).toUpperCase() === 'OFF') return 'Email off';
  var props = PropertiesService.getScriptProperties();
  var amber = settingNum_('ALERT_AMBER_PCT') || 80, red = settingNum_('ALERT_RED_PCT') || 100;
  var dl = settingNum_('DEADLINE_ALERT_DAYS') || 7;
  var notify = [dl, 3, 1, 0, -1];
  var list = listProjects_(systemUser_(), {}).filter(function (p) { return p.Status !== 'Closed'; });
  var byPartner = {};
  var add = function (pid, item) { (byPartner[pid] = byPartner[pid] || { budget: [], deadline: [], compliance: [] })[item.k].push(item.row); };
  var newFlags = {};
  list.forEach(function (p) {
    if (p.BudgetHours) {
      var lvl = p.BudgetPct >= red ? 'RED' : p.BudgetPct >= amber ? 'AMBER' : '';
      var key = 'ALERT_' + p.ProjectID;
      var prev = props.getProperty(key) || '';
      if (lvl && lvl !== prev && !(prev === 'RED' && lvl === 'AMBER')) {
        add(p.Partner, { k: 'budget', row: [p.ProjectID, p.ClientName, p.BudgetHours, p.ActualHours, p.BudgetPct + '%', lvl] });
        newFlags[key] = lvl;
      }
    }
    if (p.Deadline !== '' && notify.indexOf(p.DaysLeft) >= 0) {
      add(p.Partner, { k: 'deadline', row: [p.ProjectID, p.ClientName, p.Deadline, p.DaysLeft < 0 ? 'OVERDUE' : p.DaysLeft + ' day(s)', p.Status] });
    }
  });
  var today = today_();
  var pmap = {};
  list.forEach(function (p) { pmap[p.ProjectID] = p; });
  readAll_('Compliance').forEach(function (c) {
    var dleft = diffDays_(today, c.DueDate);
    if ([dl, 3, 1, 0].indexOf(dleft) < 0) return;
    var row = [c.Title, c.Category, c.DueDate, dleft + ' day(s)', c.ProjectID || '-'];
    if (c.ProjectID && pmap[c.ProjectID]) add(pmap[c.ProjectID].Partner, { k: 'compliance', row: row });
    else admins_().forEach(function (a) { add(a.UserID, { k: 'compliance', row: row }); });
  });
  Object.keys(byPartner).forEach(function (pid) {
    var u = findBy_('Users', pid);
    if (!u || !u.Email || u.Active !== 'Y') return;
    var g = byPartner[pid], body = '';
    if (g.budget.length) body += '<h4>Budget alerts</h4>' + table_(['Project', 'Client', 'Budget Hrs', 'Actual Hrs', '% Used', 'Level'], g.budget);
    if (g.deadline.length) body += '<h4>Project deadlines</h4>' + table_(['Project', 'Client', 'Deadline', 'Due in', 'Status'], g.deadline);
    if (g.compliance.length) body += '<h4>Compliance due dates</h4>' + table_(['Compliance', 'Category', 'Due Date', 'Due in', 'Project'], g.compliance);
    send_(u.Email, 'Alerts: ' + (g.budget.length ? g.budget.length + ' budget, ' : '') + g.deadline.length + ' deadline, ' + g.compliance.length + ' compliance', mailHtml_('Daily alerts – ' + today, body));
  });
  Object.keys(newFlags).forEach(function (k) { props.setProperty(k, newFlags[k]); });
  audit_('system', 'EMAIL', 'Notify', 'dailyAlerts', _SENT + ' emails');
  return _SENT + ' emails';
}

/* ---------- Admin tools ---------- */
function sendTestEmail_(admin) {
  if (!admin.Email) throw new Error('Add your email address to your user profile first.');
  var ok = send_(admin.Email, 'Test email from the Time Tracker', mailHtml_('Test email', '<p>Email delivery is working.</p><p>Remaining quota today: ' + quota_() + '</p>'));
  if (!ok) throw new Error('Sending failed. Check the Apps Script execution log.');
  return { sentTo: admin.Email, remaining: quota_() };
}

function emailQuota_() {
  return { remaining: quota_(), mode: setting_('EMAIL_MODE'), users: readAll_('Users').filter(function (u) { return u.Active === 'Y'; }).length };
}
