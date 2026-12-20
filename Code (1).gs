/**
 * File: Code.gs
 * Web app entry point, the single API router used by the browser, and
 * the role / team permission helpers shared by all modules.
 */

function doGet() {
  var t = HtmlService.createTemplateFromFile('Index');
  var firm = 'Demo CA Firm';
  try { firm = setting_('FIRM_NAME') || firm; } catch (e) {}
  t.firmName = firm;
  try {
    var url = ScriptApp.getService().getUrl();
    if (url && !setting_('APP_URL')) withLock_(function () { saveSetting_('APP_URL', url, 'system'); });
  } catch (e) {}
  return t.evaluate()
    .setTitle(firm + ' – Time Tracker')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.DEFAULT);
}

function include(name) { return HtmlService.createHtmlOutputFromFile(name).getContent(); }

/**
 * Action table: name -> [handler function name, allowed roles]
 * (names are resolved at call time so file load order does not matter)
 * Roles: A = Admin/Partner, M = Manager/Senior, S = Staff/Article
 */
var ACTIONS = {
  bootstrap:        ['bootstrap_', 'AMS'],
  changePassword:   ['changePassword_', 'AMS'],
  // masters
  listUsers:        ['listUsers_', 'AM'],
  saveUser:         ['saveUser_', 'A'],
  resetPassword:    ['adminResetPassword_', 'A'],
  bulkUsers:        ['bulkUsers_', 'A'],
  listClients:      ['listClients_', 'AM'],
  saveClient:       ['saveClient_', 'AM'],   // managers only if senior designation (checked in saveClient_)
  deleteClient:     ['deleteClient_', 'A'],
  bulkClients:      ['bulkClients_', 'AM'],    // senior designations only (checked inside)
  bulkTemplate:     ['bulkTemplate_', 'AM'],   // users template: admin; clients template: seniors
  listProjects:     ['listProjects_', 'AMS'],
  saveProject:      ['saveProject_', 'AM'],  // managers: new projects + projects they manage
  setProjectStatus: ['setProjectStatus_', 'AM'],
  listMaster:       ['listMaster_', 'AMS'],
  saveMaster:       ['saveMaster_', 'A'],
  deleteMaster:     ['deleteMaster_', 'A'],
  // timesheets
  getDay:           ['getDay_', 'AMS'],
  saveEntry:        ['saveEntry_', 'AMS'],
  deleteEntry:      ['deleteEntry_', 'AMS'],
  submitDay:        ['submitDay_', 'AMS'],
  myEntries:        ['myEntries_', 'AMS'],
  pending:          ['pendingApprovals_', 'AM'],
  decideEntries:    ['decideEntries_', 'AM'],
  // OPE
  listClaims:       ['listClaims_', 'AMS'],
  saveClaim:        ['saveClaim_', 'AMS'],
  deleteClaim:      ['deleteClaim_', 'AMS'],
  decideClaims:     ['decideClaims_', 'AM'],
  reimburseClaims:  ['reimburseClaims_', 'A'],
  // leave
  listLeaves:       ['listLeaves_', 'AMS'],
  applyLeave:       ['applyLeave_', 'AMS'],
  cancelLeave:      ['cancelLeave_', 'AMS'],
  decideLeaves:     ['decideLeaves_', 'AM'],
  attendance:       ['attendance_', 'AMS'],
  // compliance
  compliance:       ['complianceView_', 'AMS'],
  // reports
  dashboard:        ['dashboard_', 'AM'],
  report:           ['report_', 'AM'],
  exportReport:     ['exportReport_', 'AM'],
  auditLog:         ['auditLog_', 'A'],
  // admin tools
  sendTestEmail:    ['sendTestEmail_', 'A'],
  emailQuota:       ['emailQuota_', 'A']
};

/** The only server function the browser calls. Always returns {ok, data|error}. */
function api(action, token, payload) {
  try {
    payload = payload || {};
    if (action === 'login') return { ok: true, data: doLogin_(payload.userId, payload.password) };
    if (action === 'logout') return { ok: true, data: doLogout_(token) };
    var def = ACTIONS[action];
    if (!def) throw new Error('Unknown action: ' + action);
    var user = sessionUser_(token);
    var code = roleCode_(user.Role);
    if (def[1].indexOf(code) < 0) throw new Error('You do not have permission for this action.');
    if (user.MustReset === 'Y' && action !== 'changePassword' && action !== 'bootstrap') {
      throw new Error('Please change your temporary password first.');
    }
    var fn = globalThis[def[0]];
    if (typeof fn !== 'function') throw new Error('Handler missing: ' + def[0]);
    var data = fn(user, payload);
    return { ok: true, data: data === undefined ? null : JSON.parse(JSON.stringify(data)) };
  } catch (e) {
    var msg = (e && e.message) ? e.message : String(e);
    if (msg !== 'SESSION_EXPIRED') console.error(action + ': ' + msg + (e && e.stack ? '\n' + e.stack : ''));
    return { ok: false, error: msg };
  }
}

/* ---------------- Permission helpers ---------------- */
function roleCode_(role) { return role === ROLES.ADMIN ? 'A' : role === ROLES.MANAGER ? 'M' : 'S'; }
function isAdmin_(u) { return u.Role === ROLES.ADMIN; }
/** Staff and Articles: own entries only, cannot approve. */
function isStaffLike_(role) { return role === ROLES.STAFF || role === ROLES.ARTICLE; }

/** Admins, plus users whose designation is listed in SENIOR_DESIGNATIONS (Partner, Director, Senior Manager). */
function isSenior_(u) {
  if (!u) return false;
  if (isAdmin_(u)) return true;
  var list = String(setting_('SENIOR_DESIGNATIONS') || '').split(',').map(function (x) { return x.trim().toLowerCase(); }).filter(String);
  return list.indexOf(String(u.Designation || '').trim().toLowerCase()) >= 0;
}

/**
 * Does this user fill timesheets? Users column FillsTimesheet: 'Y' / 'N'.
 * Blank (older rows) = Yes for everyone except the built-in ADMIN login.
 * Users who don't fill timesheets are left out of hours, utilisation, cost and reminders.
 */
function fillsTimesheet_(u) {
  if (!u) return false;
  var v = String(u.FillsTimesheet || '').toUpperCase();
  if (v === 'Y') return true;
  if (v === 'N') return false;
  return String(u.UserID).toUpperCase() !== 'ADMIN';
}

/** Map of UserID -> true for users who do NOT fill timesheets (their rows are excluded from totals). */
function nonFilers_() {
  var m = {};
  readAll_('Users').forEach(function (x) { if (!fillsTimesheet_(x)) m[x.UserID] = true; });
  return m;
}

/** UserIDs this user may see: Admin = everyone, Manager = self + reporting tree, Staff = self. */
function visibleUserIds_(u) {
  var users = readAll_('Users');
  if (isAdmin_(u)) return users.map(function (x) { return x.UserID; });
  var ids = [u.UserID];
  if (u.Role === ROLES.MANAGER) {
    var frontier = [u.UserID], guard = 0;
    while (frontier.length && guard++ < 20) {
      var next = [];
      users.forEach(function (x) {
        if (frontier.indexOf(x.ReportsTo) >= 0 && ids.indexOf(x.UserID) < 0) { ids.push(x.UserID); next.push(x.UserID); }
      });
      frontier = next;
    }
  }
  return ids;
}

/** Can `approver` approve items belonging to `ownerId`? */
function canApprove_(approver, ownerId) {
  if (approver.UserID === ownerId) {
    // Only a partner/admin with nobody above them may self-approve.
    var me = findBy_('Users', ownerId);
    return isAdmin_(approver) && !(me && me.ReportsTo);
  }
  if (isAdmin_(approver)) return true;
  return approver.Role === ROLES.MANAGER && visibleUserIds_(approver).indexOf(ownerId) >= 0;
}

/** Projects the user may book time / OPE against. */
function bookableProjects_(u) {
  return readAll_('Projects').filter(function (p) {
    if (p.Status === 'Closed') return false;
    return isAssigned_(p, u.UserID);
  });
}

function isAssigned_(p, userId) {
  if (p.Partner === userId || p.Manager === userId) return true;
  return splitIds_(p.AssignedStaff).indexOf(userId) >= 0;
}

/** Projects visible in lists/reports for this user. */
function visibleProjects_(u) {
  var all = readAll_('Projects');
  if (isAdmin_(u)) return all;
  var team = visibleUserIds_(u);
  return all.filter(function (p) {
    if (p.Partner === u.UserID || p.Manager === u.UserID) return true;
    var staff = splitIds_(p.AssignedStaff);
    if (u.Role === ROLES.MANAGER) return staff.some(function (s) { return team.indexOf(s) >= 0; });
    return staff.indexOf(u.UserID) >= 0;
  });
}

function splitIds_(s) {
  return String(s || '').split(/[,;\s]+/).map(function (x) { return x.trim().toUpperCase(); }).filter(String);
}

function publicUser_(u) {
  return { UserID: u.UserID, Name: u.Name, Email: u.Email, Designation: u.Designation, Role: u.Role, ReportsTo: u.ReportsTo, Active: u.Active, LastLogin: u.LastLogin,
    FillsTimesheet: fillsTimesheet_(u) ? 'Y' : 'N' };
}

/* ---------------- Bootstrap: everything the UI needs after login ---------------- */
function bootstrap_(u) {
  var st = settings_();
  var users = readAll_('Users');
  var visibleIds = visibleUserIds_(u);
  var nameOf = {};
  users.forEach(function (x) { nameOf[x.UserID] = x.Name; });
  var out = {
    me: publicUser_(u),
    mustReset: u.MustReset === 'Y',
    isSenior: isSenior_(u),
    fillsTimesheet: fillsTimesheet_(u),
    firmName: st.FIRM_NAME,
    today: today_(),
    fy: fyOf_(today_()),
    settings: {
      BACKDATE_DAYS: num_(st.BACKDATE_DAYS), MAX_HOURS_DAY: num_(st.MAX_HOURS_DAY), WARN_HOURS_DAY: num_(st.WARN_HOURS_DAY),
      ALERT_AMBER_PCT: num_(st.ALERT_AMBER_PCT), ALERT_RED_PCT: num_(st.ALERT_RED_PCT), MAX_RECEIPT_MB: num_(st.MAX_RECEIPT_MB),
      MARGIN_ALERT_PCT: num_(st.MARGIN_ALERT_PCT), STD_HOURS_DAY: num_(st.STD_HOURS_DAY) || 8
    },
    services: SERVICES,
    projectStatuses: PROJECT_STATUSES,
    opeCategories: OPE_CATEGORIES,
    leaveTypes: LEAVE_TYPES,
    roles: [ROLES.ADMIN, ROLES.MANAGER, ROLES.STAFF, ROLES.ARTICLE],
    roleLabels: ROLE_LABELS,
    ncCodes: readAll_('NCCodes').filter(function (c) { return c.Active !== 'N'; }).map(function (c) { return { Code: c.Code, Name: c.Name }; }),
    bookable: bookableProjects_(u).map(function (p) {
      return { ProjectID: p.ProjectID, ClientCode: p.ClientCode, Description: p.Description, Service: p.Service };
    }),
    clients: readAll_('Clients').map(function (c) { return { ClientCode: c.ClientCode, Name: c.Name }; }),
    users: users.filter(function (x) { return visibleIds.indexOf(x.UserID) >= 0 || isAdmin_(u) || !isStaffLike_(x.Role); })
      .map(function (x) { return { UserID: x.UserID, Name: x.Name, Designation: x.Designation, Role: x.Role, ReportsTo: x.ReportsTo, Active: x.Active }; }),
    teamIds: visibleIds,
    designations: readAll_('RateCard').sort(function (a, b) { return a.SortOrder - b.SortOrder; }).map(function (r) { return r.Designation; }),
    pendingCount: 0
  };
  if (!isStaffLike_(u.Role)) {
    try { var p = pendingApprovals_(u, {}); out.pendingCount = p.timesheets.length + p.claims.length + p.leaves.length; } catch (e) {}
  }
  return out;
}
