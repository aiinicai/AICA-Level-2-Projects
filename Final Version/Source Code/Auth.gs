/**
 * File: Auth.gs
 * Custom user ID + password login, salted & stretched SHA-256 hashes,
 * session tokens in CacheService, account lockout, password changes.
 */

var HASH_ROUNDS = 200;
var MAX_FAILED = 5;
var LOCK_MINUTES = 15;

function hash_(salt, pwd) {
  var h = salt + '|' + pwd;
  for (var i = 0; i < HASH_ROUNDS; i++) {
    var bytes = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, h + '|' + salt, Utilities.Charset.UTF_8);
    h = bytes.map(function (b) { var v = (b < 0 ? b + 256 : b).toString(16); return v.length === 1 ? '0' + v : v; }).join('');
  }
  return h;
}

function newSalt_() { return Utilities.getUuid().replace(/-/g, ''); }

/** Temporary password, e.g. "Tk7#m2Qa9p" – avoids look-alike characters. */
function tempPassword_() {
  var U = 'ABCDEFGHJKLMNPQRSTUVWXYZ', L = 'abcdefghijkmnpqrstuvwxyz', D = '23456789', S = '#@$%';
  var all = U + L + D;
  var pick = function (set) { return set.charAt(Math.floor(Math.random() * set.length)); };
  var p = pick(U) + pick(L) + pick(D) + pick(S);
  for (var i = 0; i < 6; i++) p += pick(all);
  return p.split('').sort(function () { return Math.random() - 0.5; }).join('');
}

/** Standard first-login password for new users (setting DEFAULT_PASSWORD). Users must change it at first login. */
function defaultPassword_() {
  var p = String(setting_('DEFAULT_PASSWORD') || '').trim();
  return p || 'Welcome@123';
}

function checkPasswordPolicy_(pwd) {
  if (!pwd || pwd.length < 8) throw new Error('Password must be at least 8 characters.');
  if (!/[A-Za-z]/.test(pwd) || !/[0-9]/.test(pwd)) throw new Error('Password must contain letters and numbers.');
}

function sessionSeconds_() {
  var h = Math.min(6, Math.max(1, settingNum_('SESSION_HOURS') || 6));
  return h * 3600;
}

/** Public: log in with user ID + password. */
function doLogin_(userId, password) {
  userId = String(userId || '').trim().toUpperCase();
  if (!userId || !password) throw new Error('Enter your user ID and password.');
  return withLock_(function () {
    var u = findBy_('Users', userId);
    if (!u || u.Active !== 'Y') {
      audit_(userId, 'LOGIN_FAIL', 'Users', userId, 'Unknown or inactive user');
      throw new Error('Invalid user ID or password.');
    }
    var now = new Date().getTime();
    if (u.LockedUntil && Number(u.LockedUntil) > now) {
      var mins = Math.ceil((Number(u.LockedUntil) - now) / 60000);
      throw new Error('Account locked after too many failed attempts. Try again in ' + mins + ' minute(s) or ask the admin to reset your password.');
    }
    if (hash_(u.Salt, password) !== u.PwdHash) {
      var fails = num_(u.FailedCount) + 1;
      var ch = { FailedCount: fails };
      if (fails >= MAX_FAILED) { ch.LockedUntil = String(now + LOCK_MINUTES * 60000); ch.FailedCount = 0; }
      update_('Users', userId, ch, userId);
      audit_(userId, 'LOGIN_FAIL', 'Users', userId, 'Wrong password (' + fails + ')');
      throw new Error(fails >= MAX_FAILED ? 'Too many failed attempts. Account locked for ' + LOCK_MINUTES + ' minutes.' : 'Invalid user ID or password.');
    }
    update_('Users', userId, { FailedCount: 0, LockedUntil: '', LastLogin: nowStr_() }, userId);
    audit_(userId, 'LOGIN', 'Users', userId, '');
    var token = Utilities.getUuid() + Utilities.getUuid().slice(0, 8);
    CacheService.getScriptCache().put('S_' + token, userId, sessionSeconds_());
    return { token: token, mustReset: u.MustReset === 'Y' };
  });
}

/** Resolve a session token to the live user record (or throw). Sliding expiry. */
function sessionUser_(token) {
  if (!token) throw new Error('SESSION_EXPIRED');
  var cache = CacheService.getScriptCache();
  var userId = cache.get('S_' + token);
  if (!userId) throw new Error('SESSION_EXPIRED');
  var u = findBy_('Users', userId);
  if (!u || u.Active !== 'Y') { cache.remove('S_' + token); throw new Error('SESSION_EXPIRED'); }
  cache.put('S_' + token, userId, sessionSeconds_());
  return u;
}

function doLogout_(token) {
  if (token) CacheService.getScriptCache().remove('S_' + token);
  return true;
}

function changePassword_(user, p) {
  checkPasswordPolicy_(p.newPassword);
  if (p.newPassword === p.oldPassword) throw new Error('New password must be different from the current one.');
  if (p.newPassword === defaultPassword_()) throw new Error('Please choose your own password, not the standard first-login password.');
  return withLock_(function () {
    var u = findBy_('Users', user.UserID);
    if (hash_(u.Salt, p.oldPassword || '') !== u.PwdHash) throw new Error('Current password is incorrect.');
    var salt = newSalt_();
    update_('Users', u.UserID, { Salt: salt, PwdHash: hash_(salt, p.newPassword), MustReset: 'N' }, user.UserID);
    audit_(user.UserID, 'PASSWORD_CHANGE', 'Users', u.UserID, '');
    return true;
  });
}

/** Admin: reset a user's password to a new temporary one (user must change it on login). */
function adminResetPassword_(admin, p) {
  return withLock_(function () {
    var u = findBy_('Users', p.UserID);
    if (!u) throw new Error('User not found.');
    var temp = tempPassword_(), salt = newSalt_();
    update_('Users', u.UserID, { Salt: salt, PwdHash: hash_(salt, temp), MustReset: 'Y', FailedCount: 0, LockedUntil: '' }, admin.UserID);
    audit_(admin.UserID, 'PASSWORD_RESET', 'Users', u.UserID, 'Temporary password issued');
    return { UserID: u.UserID, Name: u.Name, TempPassword: temp };
  });
}
