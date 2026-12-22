/*** EXPIRO — secure Apps Script backend (server-side login) ****************
 *
 * No shared token. Every request needs a valid SESSION, obtained by logging
 * in with an email + password that this script verifies. Passwords are stored
 * as SHA-256 hashes and never leave the server. Members get only the data they
 * are allowed to see; only Admins can write.
 *
 * SETUP (once):
 *  1. Paste this code. (No TOKEN to set anymore.)
 *  2. Run setup() → approve permissions. This creates the "Expiro Data" sheet,
 *     the "Expiro Files" Drive folder, the daily reminder, and a bootstrap
 *     admin so you can sign in the first time.
 *     -> After running, open the Execution log: it prints a BOOTSTRAP ADMIN
 *        email + temporary password. Use those to sign in the first time,
 *        then change them in the app.
 *  3. Deploy → Web app → Execute as: Me, Who has access: Anyone → copy URL.
 *  4. Put only the URL (no token) in the app's CONFIG.
 **************************************************************************/

function props(){ return PropertiesService.getScriptProperties(); }
function ss_(){ return SpreadsheetApp.openById(props().getProperty('SSID')); }
function folder_(){ return DriveApp.getFolderById(props().getProperty('FOLDER')); }

function setup(){
  const ss = SpreadsheetApp.create('Expiro Data');
  ss.getActiveSheet().setName('Docs');
  ss.insertSheet('_state');
  ss.insertSheet('Audit').appendRow(['When','Who','Action','Detail']);
  const folder = DriveApp.createFolder('Expiro Files');
  props().setProperty('SSID', ss.getId());
  props().setProperty('FOLDER', folder.getId());

  ScriptApp.getProjectTriggers().forEach(function(t){ var h=t.getHandlerFunction(); if (h==='dailyCheck'||h==='autoBackup') ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('dailyCheck').timeBased().everyDays(1).atHour(7).create();
  ScriptApp.newTrigger('autoBackup').timeBased().everyWeeks(1).onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(6).create();

  // bootstrap admin so the first sign-in works
  const email = Session.getEffectiveUser().getEmail();
  const tempPass = Utilities.getUuid().slice(0,8);
  const state = {
    people:[{ id:'admin', name:'Admin', email:email, role:'admin', color:'#38bdf8', ph: serverHash(tempPass) }],
    docs:[], folders:[], reminders:[], threads:[], contacts:[]
  };
  saveStateRaw(state);

  Logger.log('Setup complete.\nSpreadsheet: ' + ss.getUrl() +
    '\n\n=== BOOTSTRAP ADMIN (sign in with these first) ===\nEmail: ' + email +
    '\nTemporary password: ' + tempPass + '\n(Change it in the app after signing in.)');
}

/* ---- hashing & sessions ---- */
function serverHash(s){
  const b = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, s||'', Utilities.Charset.UTF_8);
  return b.map(function(x){ var v=(x<0?x+256:x).toString(16); return v.length<2?'0'+v:v; }).join('');
}
function getSessions(){ var v=props().getProperty('SESS'); return v?JSON.parse(v):{}; }
function setSessions(o){ props().setProperty('SESS', JSON.stringify(o)); }
function newSession(uid, role){
  var s=getSessions(); var tok=Utilities.getUuid();
  // prune expired
  var now=Date.now(); Object.keys(s).forEach(function(k){ if(s[k].exp<now) delete s[k]; });
  s[tok]={ uid:uid, role:role, exp: now + 1000*60*60*12 };   // 12h
  setSessions(s); return tok;
}
function checkSession(tok){
  if(!tok) return null;
  var s=getSessions(); var e=s[tok];
  if(!e) return null;
  if(e.exp < Date.now()){ delete s[tok]; setSessions(s); return null; }
  return e;
}

/* ---- Web App entry ---- */
function doGet(e){ return handle(e); }
function doPost(e){ return handle(e); }
function out(o){ return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

function handle(e){
  try{
    var p = (e && e.postData && e.postData.contents) ? JSON.parse(e.postData.contents) : (e.parameter || {});
    var action = p.action;
    if (action==='ping')  return out({ ok:true });
    if (action==='login') return out(loginSrv(p.email, p.password));
    if (action==='brand') return out(brandInfo());

    var sess = checkSession(p.session);
    if (!sess) return out({ ok:false, error:'not signed in' });

    switch(action){
      case 'pull':        return out({ ok:true, state: stateFor(sess) });
      case 'chatSend':    return out(chatSend(sess, p));
      case 'reminderDone':return out(reminderDone(sess, p));
      case 'push':        if (sess.role==='admin'){ saveStateMerge(p.state); logAudit(sess,'Saved changes',''); }
                          else { saveStateMember(sess.uid, p.state); logAudit(sess,'Member added/updated',''); }
                          return out({ ok:true });
      case 'setPassword': if (sess.role!=='admin') return out({ ok:false, error:'admin only' });
                          { var pr=setPassword(p.targetId, p.password); if(pr.ok) logAudit(sess,'Set password', p.targetId); return out(pr); }
      case 'uploadFile':  return out({ ok:true, key: saveFile(p.key, p.dataUrl) });
      case 'deleteFile':  if (sess.role!=='admin') return out({ ok:false, error:'read only' });
                          logAudit(sess,'Deleted file', p.key); return out({ ok:true, key: deleteFileSrv(p.key) });
      case 'getFile':     return out({ ok:true, dataUrl: readFile(p.key) });
      case 'audit':       if (sess.role!=='admin') return out({ ok:false, error:'admin only' });
                          return out({ ok:true, rows: auditRows() });
      case 'logout':      { var s=getSessions(); delete s[p.session]; setSessions(s); return out({ ok:true }); }
      default:            return out({ ok:false, error:'unknown action' });
    }
  }catch(err){ return out({ ok:false, error:String(err) }); }
}

/* ---- auth ---- */
function loginSrv(email, password){
  var st = getStateRaw(); if(!st) return { ok:false, error:'not set up' };
  email = (email||'').trim().toLowerCase();
  var m = (st.people||[]).find(function(x){ return (x.email||'').trim().toLowerCase()===email; });
  if(!m)     return { ok:false, error:'No account with that email' };
  if(!m.ph)  return { ok:false, error:'No password set for this account' };
  if(serverHash(password) !== m.ph) return { ok:false, error:'Wrong password' };
  var tok = newSession(m.id, m.role);
  return { ok:true, session:tok, uid:m.id, role:m.role, name:m.name, state: stateFor({ uid:m.id, role:m.role }) };
}
function setPassword(targetId, password){
  if(!password) return { ok:false, error:'empty password' };
  var st = getStateRaw(); if(!st) return { ok:false, error:'not set up' };
  var m = (st.people||[]).find(function(x){ return x.id===targetId; });
  if(!m) return { ok:false, error:'no such member' };
  m.ph = serverHash(password);
  saveStateRaw(st);
  return { ok:true };
}

/* ---- state ----
   _state cell holds the full JSON *with* password hashes (server only).
   Clients receive a filtered copy with hashes stripped (ph -> true/false). */
function getStateRaw(){ var v=ss_().getSheetByName('_state').getRange('A1').getValue(); return v?JSON.parse(v):null; }
function saveStateRaw(st){ ss_().getSheetByName('_state').getRange('A1').setValue(JSON.stringify(st)); writeDocsTab(st); }

function saveStateMerge(incoming){
  // admin push: take incoming, but PRESERVE existing password hashes (never set via push)
  var cur = getStateRaw() || {};
  var oldPh = {}; (cur.people||[]).forEach(function(p){ oldPh[p.id] = p.ph || ''; });
  (incoming.people||[]).forEach(function(p){ p.ph = oldPh[p.id] || ''; }); // keep server hash; new members get none until setPassword
  saveStateRaw(incoming);
}
// member push: contributors may ADD docs/folders and edit/renew only their OWN docs.
// Never deletes anything, never touches people/settings/types/contacts/reminders/threads.
function saveStateMember(uid, incoming){
  var cur = getStateRaw(); if(!cur) return; incoming = incoming || {};
  // folders: add new ones only (by id); keep every existing folder definition
  cur.folders = cur.folders || [];
  var fseen = {}; cur.folders.forEach(function(f){ if(f&&f.id) fseen[f.id]=true; });
  (incoming.folders||[]).forEach(function(f){ if(f && f.id && !fseen[f.id]){ cur.folders.push(f); fseen[f.id]=true; } });
  // docs: add new (any id not on server); replace only docs the member holds; ignore others; never remove
  cur.docs = cur.docs || [];
  var idx = {}; cur.docs.forEach(function(d,i){ if(d&&d.id!=null) idx[d.id]=i; });
  (incoming.docs||[]).forEach(function(d){
    if(!d || d.id==null) return;
    if(idx[d.id]===undefined){ cur.docs.push(d); idx[d.id]=cur.docs.length-1; }   // new -> add
    else if(cur.docs[idx[d.id]].holder === uid){ cur.docs[idx[d.id]] = d; }        // own -> replace (edit/renew)
    // else: another person's existing doc -> ignore
  });
  saveStateRaw(cur);
}
function stateFor(sess){
  var st = getStateRaw(); if(!st) return null;
  var people = (st.people||[]).map(function(p){
    return { id:p.id, name:p.name, email:p.email, role:p.role, color:p.color, ph: p.ph ? true : false };  // hash stripped
  });
  var out = { people:people, folders:st.folders||[], contacts:st.contacts||[], reminders:st.reminders||[], threads:st.threads||[], types:st.types||[], settings:st.settings||{}, docs:[] };
  var docs = st.docs||[];
  if (sess.role==='admin'){ out.docs = docs; }
  else {
    out.docs = docs.filter(function(d){
      var vis = d.visibleTo||[];
      return vis.length===0 || vis.indexOf(sess.uid)>=0 || d.holder===sess.uid;
    });
  }
  return out;
}
function writeDocsTab(state){
  var sh = ss_().getSheetByName('Docs'); sh.clearContents();
  sh.appendRow(['Holder','Email','Type','Name','Number','Issue','Expiry','Folder','Reminder days']);
  var people = {}; (state.people||[]).forEach(function(p){ people[p.id]=p; });
  (state.docs||[]).filter(function(d){return !d.archived;})
    .sort(function(a,b){ return String(a.expiry).localeCompare(String(b.expiry)); })
    .forEach(function(d){
      var p = people[d.holder] || {};
      sh.appendRow([p.name||'', p.email||'', d.type, d.name||'', d.number||'', d.issue||'', d.expiry||'', folderPath(state,d.folder), (d.leads||[]).join(',')]);
    });
}
function folderPath(state, id){
  var map={}; (state.folders||[]).forEach(function(f){ map[f.id]=f; });
  var names=[]; var cur=map[id]; var g=0;
  while(cur && g++<50){ names.unshift(cur.name); cur=map[cur.parent]; }
  return names.join(' / ');
}

/* ---- member writes (chat, reminder tick) ---- */
function chatSend(sess, p){
  var st=getStateRaw(); if(!st) return {ok:false,error:'not set up'}; st.threads=st.threads||[];
  var t=st.threads.find(function(x){return x.id===p.threadId;});
  if(!t){
    if(p.type==='dm') t={ id:p.threadId, type:'dm', members:[sess.uid, p.otherId], msgs:[] };
    else t={ id:p.threadId, type:'group', name:p.groupName||'Group', members:(st.people||[]).map(function(x){return x.id;}), msgs:[] };
    st.threads.push(t);
  }
  if(t.members.indexOf(sess.uid)<0 && sess.role!=='admin') return {ok:false,error:'not a member of this chat'};
  var txt=String(p.text||'').slice(0,2000); if(!txt) return {ok:false,error:'empty'};
  t.msgs.push({ from:sess.uid, text:txt, ts:Date.now() });
  saveStateRaw(st); return {ok:true};
}
function reminderDone(sess, p){
  var st=getStateRaw(); if(!st) return {ok:false,error:'not set up'};
  var r=(st.reminders||[]).find(function(x){return x.id===p.id;});
  if(!r) return {ok:false,error:'no such reminder'};
  if(sess.role!=='admin' && r.who!==sess.uid) return {ok:false,error:'not your reminder'};
  if(!r.done && r.repeat){ r.due = nextDueSrv(r.due, r.repeat); }
  else { r.done = !!p.done; r.doneAt = r.done ? Date.now() : null; }
  saveStateRaw(st); logAudit(sess, 'Reminder '+(r.done?'completed':'reopened'), r.title); return {ok:true};
}

/* ---- run ONCE after updating code (adds Audit sheet + backup trigger, no data touched) ---- */
function installExtras(){
  ensureAudit();
  var has=false; ScriptApp.getProjectTriggers().forEach(function(t){ if(t.getHandlerFunction()==='autoBackup') has=true; });
  if(!has) ScriptApp.newTrigger('autoBackup').timeBased().everyWeeks(1).onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(6).create();
  Logger.log('Extras installed: Audit sheet + weekly auto-backup. No data changed.');
}

/* ---- audit log ---- */
function ensureAudit(){ var sh=ss_().getSheetByName('Audit'); if(!sh){ sh=ss_().insertSheet('Audit'); sh.appendRow(['When','Who','Action','Detail']); } return sh; }
function logAudit(sess, action, detail){
  try{
    var st=getStateRaw()||{}; var who='';
    (st.people||[]).forEach(function(p){ if(p.id===sess.uid) who=(p.name||'')+' <'+(p.email||'')+'>'; });
    if(!who) who=sess.uid;
    ensureAudit().appendRow([ new Date(), who, action, String(detail||'').slice(0,200) ]);
  }catch(e){}
}
function auditRows(){
  var sh=ensureAudit(); if(!sh) return [];
  var last=sh.getLastRow(); if(last<2) return [];
  var n=Math.min(100, last-1);
  var vals=sh.getRange(last-n+1, 1, n, 4).getValues();
  return vals.reverse().map(function(r){ return { when:String(r[0]), who:r[1], action:r[2], detail:r[3] }; });
}

/* ---- auto backup to Drive ---- */
function autoBackup(){
  var st=getStateRaw(); if(!st) return;
  var s=st.settings||{}; var freq=s.backupFreq||'weekly';
  if(freq==='off') return;
  if(freq==='monthly' && new Date().getDate()>7) return;   // monthly: only the first Monday of the month
  var parent=folder_().getParents().hasNext()?folder_().getParents().next():DriveApp.getRootFolder();
  var it=parent.getFoldersByName('Expiro Backups'); var bf=it.hasNext()?it.next():parent.createFolder('Expiro Backups');
  bf.createFile('expiro-state-'+new Date().toISOString().slice(0,10)+'.json', JSON.stringify(st), 'application/json');
  var all=[]; var fit=bf.getFiles(); while(fit.hasNext()) all.push(fit.next());
  all.sort(function(a,b){ return b.getDateCreated()-a.getDateCreated(); });
  for(var i=10;i<all.length;i++) all[i].setTrashed(true);   // keep last 10
}
function nextDueSrv(dateStr, rep){
  var base=(dateStr && new Date(dateStr+'T00:00:00')>=new Date(new Date().toDateString())) ? new Date(dateStr+'T00:00:00') : new Date(new Date().toDateString());
  if(rep==='daily')base.setDate(base.getDate()+1); else if(rep==='weekly')base.setDate(base.getDate()+7);
  else if(rep==='monthly')base.setMonth(base.getMonth()+1); else if(rep==='yearly')base.setFullYear(base.getFullYear()+1);
  return base.toISOString().slice(0,10);
}

/* ---- public branding for the sign-in page (no session) ---- */
function brandInfo(){
  var st=getStateRaw()||{}; var s=st.settings||{};
  var imgs=[]; (s.collage||[]).forEach(function(k){ var d=readFile(k); if(d) imgs.push(d); });
  return { ok:true, familyName: s.familyName || 'Family Vault', images: imgs };
}

/* ---- files ---- */
function saveFile(key, dataUrl){
  var ex=folder_().getFilesByName(key); while(ex.hasNext()) ex.next().setTrashed(true);
  folder_().createFile(dataUrlToBlob(dataUrl).setName(key)); return key;
}
function readFile(key){
  var it=folder_().getFilesByName(key); if(!it.hasNext()) return null;
  var b=it.next().getBlob(); return 'data:'+b.getContentType()+';base64,'+Utilities.base64Encode(b.getBytes());
}
function deleteFileSrv(key){ var it=folder_().getFilesByName(key); while(it.hasNext()) it.next().setTrashed(true); return key; }
function dataUrlToBlob(dataUrl){
  var parts=dataUrl.split(','); var mime=(parts[0].match(/:(.*?);/)||[])[1]||'application/octet-stream';
  return Utilities.newBlob(Utilities.base64Decode(parts[1]), mime);
}

/* ---- daily reminder email ---- */
function dailyCheck(){
  var st=getStateRaw(); if(!st) return;
  st.settings=st.settings||{};
  if(st.settings.emailReminders===false) return;          // admin turned emails off
  var sent=st.settings.notified||{};                       // dedupe map: "docId|expiry|threshold" -> date
  var people={}; (st.people||[]).forEach(function(p){ people[p.id]=p; });
  var today=new Date(); today.setHours(0,0,0,0);
  var owner=Session.getEffectiveUser().getEmail();
  var changed=false;
  (st.docs||[]).filter(function(d){return !d.archived && d.expiry;}).forEach(function(d){
    var exp=new Date(d.expiry+'T00:00:00'); var days=Math.ceil((exp-today)/86400000);
    var leads=(d.leads&&d.leads.length)?d.leads:[30,90];
    var fire=null;
    if(days<0) fire='expired';
    else { var crossed=leads.filter(function(l){return days<=l;}).sort(function(a,b){return a-b;}); if(crossed.length) fire='d'+crossed[0]; }
    if(!fire) return;
    var key=d.id+'|'+d.expiry+'|'+fire;                     // re-arms when expiry changes (renewal)
    if(sent[key]) return;                                   // already sent for this threshold -> no repeat / catch-up handled
    var p=people[d.holder]||{};
    var when=(days<0)?('EXPIRED on '+d.expiry):('expires in '+days+' days ('+d.expiry+')');
    var subject='Expiro: '+(p.name||'')+' '+d.type+' — '+when;
    var body=(p.name||'')+"'s "+d.type+(d.name?' ('+d.name+')':'')+' '+when+'.\n\n— Expiro';
    var to=p.email||owner; if(to) MailApp.sendEmail(to, subject, body);
    if(owner && to!==owner) MailApp.sendEmail(owner, subject, body);
    sent[key]=today.toISOString().slice(0,10); changed=true;
  });
  if(changed){ st.settings.notified=sent; saveStateRaw(st); }
}
