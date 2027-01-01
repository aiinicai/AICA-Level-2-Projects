/** Makes the paste-ready text files and the self-contained preview page in dist/. */
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), out = path.join(root, 'dist');
const read = (f) => fs.readFileSync(path.join(root, f), 'utf8');
const code = read('src/Code.gs'), page = read('src/Index.html'), standIn = read('tools/google-stand-in.js');
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'Timesheet-1-Code.txt'), code);
fs.writeFileSync(path.join(out, 'Timesheet-2-Index.txt'), page);
const setup = `<script>
/* PREVIEW ONLY: the real server code, running on an in-memory stand-in for Google Sheets. */
${standIn}
window.google = { script: { run: (function () {
  var g = createGoogleStandIn();
  var server = (function (SpreadsheetApp, CacheService, PropertiesService, LockService, Utilities) {
${code}
    return { api: api, setUp: setUp_ };
  })(g.SpreadsheetApp, g.CacheService, g.PropertiesService, g.LockService, g.Utilities);
  var password = server.setUp('Preview');
  window.PREVIEW_HINT = '<div class="card"><h3>Preview copy</h3><p>Password for every account:</p><div class="secret">' + password + '</div>' +
    '<p>Admin: <b>EMP001</b><br>Manager: <b>EMP003</b> (Statutory Audit)<br>Staff: <b>EMP009</b> (reports to EMP003)</p>' +
    '<p class="note">People and clients here are fictional and stays in this page. Refreshing starts again with a new password. Sign out, without refreshing, to switch accounts.</p></div>';
  var runner = function (ok, bad) { return {
    withSuccessHandler: function (f) { return runner(f, bad); },
    withFailureHandler: function (f) { return runner(ok, f); },
    api: function (t, a, d) { var sent = JSON.stringify(d); setTimeout(function () { ok(server.api(t, a, JSON.parse(sent))); }, 60); }
  }; };
  return runner();
})() } };
</script>`;
fs.writeFileSync(path.join(out, 'Timesheet-Preview.html'), page.replace('<div id="app"></div>', () => '<div id="app"></div>\n' + setup));
console.log('Built dist/');
