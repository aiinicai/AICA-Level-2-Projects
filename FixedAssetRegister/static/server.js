/* Server edition: logins, client list, auto-save, multi-user merge, attachments. */
'use strict';
let ME=null,KINDS=[],LAN=[],files=[],rev=0,base=null,filesStamp='',saveTimer=null,saving=null,offline=false;
const canEdit=()=>ME&&ME.role!=='viewer';
const isAdmin=()=>ME&&ME.role==='admin';
const when=s=>s?new Date(s).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'}):'';
const clone=o=>JSON.parse(JSON.stringify(o));
function stable(v){if(Array.isArray(v))return'['+v.map(stable).join(',')+']';if(v&&typeof v==='object')return'{'+Object.keys(v).sort().filter(k=>v[k]!==undefined).map(k=>JSON.stringify(k)+':'+stable(v[k])).join(',')+'}';return JSON.stringify(v===undefined?null:v)}

async function api(url,opt={}){
 const o={method:opt.method||'GET',headers:{'X-FAR':'1'},credentials:'same-origin'};
 if(opt.json!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(opt.json)}
 if(opt.form)o.body=opt.form;
 let r;try{r=await fetch(url,o)}catch(e){const x=new Error('Server not reachable. Check that the main computer is on.');x.net=true;throw x}
 const j=await r.json().catch(()=>({}));
 if(!r.ok){const x=new Error(j.error||('Error '+r.status));x.status=r.status;x.body=j;if(r.status===401&&ME&&url!=='/api/login'){ME=null;showAuth(false)}throw x}
 return j;
}
const fail=e=>toast(e.message);

/* ---------- auto-save with merge ---------- */
function headerStatus(){
 const c=state.client;
 $('#clientLine').textContent=(c.name||'Unnamed client')+(c.pan?' · PAN '+c.pan:'')+' · '+state.assets.length+' assets';
 const s=$('#saveStatus');s.className='status'+(ui.dirty||offline?' dirty':'');
 s.textContent=offline?'Not saved — server not reachable, retrying':ui.dirty?'Saving…':!canEdit()?'View only':(state.savedAt?'Saved '+when(state.savedAt):'');
}
function touch(){if(!canEdit())return;ui.dirty=true;headerStatus();clearTimeout(saveTimer);saveTimer=setTimeout(flush,700)}

/* three-way merge: what I changed since the last save is laid over what others saved meanwhile */
function merge3(b,m,t,hits){
 if(stable(m)===stable(b))return t;
 if(stable(t)===stable(b)||stable(t)===stable(m))return m;
 const obj=v=>v&&typeof v==='object'&&!Array.isArray(v);
 const byId=v=>Array.isArray(v)&&v.every(x=>x&&x.id);
 if(obj(m)&&obj(t)){const out={};for(const k of new Set([...Object.keys(t),...Object.keys(m)])){if(k==='savedAt'){out[k]=t[k];continue}const v=merge3(obj(b)?b[k]:undefined,m[k],t[k],hits);if(v!==undefined)out[k]=v}return out}
 if(byId(m)&&byId(t)){const map=a=>new Map((a||[]).map(x=>[x.id,x])),B=map(byId(b)?b:[]),M=map(m),T=map(t),out=[];
  for(const id of new Set([...T.keys(),...M.keys()])){const v=merge3(B.get(id),M.get(id),T.get(id),hits);if(v!==undefined)out.push(v)}return out}
 hits.n++;return m;
}
function flush(){
 clearTimeout(saveTimer);
 if(saving)return saving.then(()=>ui.dirty&&!offline?flush():null);
 if(!ui.dirty||!ui.cid)return Promise.resolve();
 const cid=ui.cid;
 saving=(async()=>{
  for(let tries=0;tries<5;tries++){
   const sent=clone(state);
   try{
    const r=await api('/api/clients/'+cid,{method:'PUT',json:{rev,state:sent}});
    rev=r.rev;base=sent;state.savedAt=r.savedAt;offline=false;
    ui.dirty=stable({...state,savedAt:0})!==stable({...sent,savedAt:0});
    if(ui.dirty)saveTimer=setTimeout(flush,400);
    return;
   }catch(e){
    if(e.status===409){
     const cur=e.body.current,theirs=normalize(cur.state),hits={n:0};
     state=normalize(merge3(base,state,clone(theirs),hits));base=theirs;rev=cur.rev;files=cur.files;
     toast(hits.n?cur.updated_by+' changed the same entry. Yours is saved; theirs is in History.':'Merged with changes made by '+cur.updated_by);
     if(!ui.draft)render();
     continue;
    }
    if(e.net){offline=true;saveTimer=setTimeout(flush,5000)}else{if(e.status===404||e.status===403)ui.dirty=false;toast('Not saved: '+e.message)}
    return;
   }
  }
 })().finally(()=>{saving=null;if(ui.cid)headerStatus()});
 return saving;
}
function mayOverwrite(btn,d){
 const cur=state.assets.find(a=>a.id===d.id);
 if(!ui.draftBase||(cur&&stable(cur)===ui.draftBase)||btn.dataset.armed==='1')return true;
 armed(btn,()=>{});toast(cur?'Someone else changed this asset while you had it open. Click again to overwrite.':'Someone else deleted this asset. Click again to save it back.');
 return false;
}
setInterval(async()=>{
 if(!ME||!ui.cid||saving)return;
 const cid=ui.cid;
 try{
  const r=await api('/api/clients/'+cid+'/rev');
  if(ui.cid!==cid||ui.dirty||saving||(r.rev===rev&&r.files===filesStamp))return;
  const typing=/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement&&document.activeElement.tagName);
  if(typing&&!ui.draft)return;
  const c=await api('/api/clients/'+cid);
  if(ui.cid!==cid||ui.dirty)return;
  state=normalize(c.state);base=clone(state);rev=c.rev;files=c.files;filesStamp=r.files;
  if(!ui.draft)render();else refreshAttachments();
 }catch(e){}
},6000);

/* ---------- attachments ---------- */
const filesOf=aid=>files.filter(f=>f.asset_id===aid);
const invoiceCount=aid=>filesOf(aid).filter(f=>f.kind==='Purchase invoice').length;
function invoiceCell(aid){const f=filesOf(aid).filter(f=>f.kind==='Purchase invoice');return f.length?`<a href="/api/files/${f[0].id}" target="_blank" rel="noopener" data-stop>View${f.length>1?' ('+f.length+')':''}</a>`:'<span class="pill half">Missing</span>'}
const size=b=>b>1048576?(b/1048576).toFixed(1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
function attachmentRows(d){
 const saved=filesOf(d.id).map(f=>`<tr><td>${esc(f.kind)}</td><td>${esc(f.name)}</td><td class="n">${size(f.size)}</td><td>${esc(f.uploaded_by)} · ${when(f.uploaded_at)}</td><td><a class="btn" href="/api/files/${f.id}" target="_blank" rel="noopener">View</a><a class="btn" href="/api/files/${f.id}?dl=1">Download</a>${canEdit()?`<button class="btn danger" data-delfile="${f.id}">Remove</button>`:''}</td></tr>`);
 const waiting=(ui.pending||[]).map((p,i)=>`<tr><td>${esc(p.kind)}</td><td>${esc(p.file.name)}</td><td class="n">${size(p.file.size)}</td><td class="warn">Uploads when you save the asset</td><td><button class="btn danger" data-delpend="${i}">Remove</button></td></tr>`);
 return saved.concat(waiting).join('')||'<tr><td colspan="5" class="muted">No document attached.</td></tr>';
}
function attachmentsHTML(d){
 return`<fieldset><legend>Purchase invoice &amp; documents</legend>
 <div class="tw"><table class="t"><thead><tr><th>Type</th><th>File</th><th class="n">Size</th><th>Added</th><th></th></tr></thead><tbody id="attRows">${attachmentRows(d)}</tbody></table></div>
 ${canEdit()?`<div class="att"><label class="fld"><span>Document type</span><select id="attKind">${opt(KINDS,'Purchase invoice')}</select></label><label class="fld"><span>File (PDF, image, Excel or Word, up to 25 MB)</span><input type="file" id="attFile" multiple accept=".pdf,.jpg,.jpeg,.png,.webp,.tif,.tiff,.xlsx,.xls,.docx,.doc,.csv"></label></div>`:''}
 </fieldset>`;
}
function refreshAttachments(){const b=$('#attRows');if(b&&ui.draft)b.innerHTML=attachmentRows(ui.draft)}
async function upload(aid,kind,list){
 const fd=new FormData();fd.append('kind',kind);list.forEach(f=>fd.append('file',f));
 const cid=ui.cid,r=await api(`/api/clients/${cid}/assets/${aid}/files`,{method:'POST',form:fd});
 if(ui.cid===cid){files=r.files;filesStamp=''}
}
async function uploadPending(aid){
 const list=ui.pending||[];ui.pending=[];if(!list.length)return;
 try{for(const p of list)await upload(aid,p.kind,[p.file]);toast('Documents uploaded');if(!ui.draft)render()}catch(e){toast('Upload failed: '+e.message)}
}
function invoiceModel(y){
 const head=[[{t:'Code'},{t:'Particulars'},{t:'Supplier'},{t:'Invoice no.'},{t:'Invoice date'},{t:'Cost as per books',n:1},{t:'Purchase invoice on record'}]];
 const rows=state.assets.filter(a=>bookRow(a,y)).sort((p,q)=>String(p.code).localeCompare(String(q.code),undefined,{numeric:true}))
  .map(a=>({k:'',id:a.id,c:[a.code,a.desc,a.supplier||'',a.invoiceNo||'',dmy(a.invoiceDate),bookCost(a),filesOf(a.id).filter(f=>f.kind==='Purchase invoice').map(f=>f.name).join(', ')||'Not attached']}));
 return{title:'Purchase invoice index — FY '+fyL(y),head,rows,cols:7,num:[5]};
}

/* ---------- screens ---------- */
function chrome(client){
 $('#clientGrp').hidden=$('#clientBtns').hidden=$('#tabs').hidden=!client;
 $('#userGrp').hidden=!ME;
 if(ME)$('#who').textContent=ME.username+' ('+ME.role+')';
}
function afterRender(){
 chrome(true);
 if(canEdit())return;
 document.querySelectorAll('#main input,#main select,#main textarea').forEach(el=>{if(!['q','fcls','fst','allYears','arType','arAsset','arGroup','arAsOn','arDetail'].includes(el.id)&&!el.dataset.rep)el.disabled=true});
 document.querySelectorAll('#bAdd,#bSaveAsset,#bDup,#bDel,#bAddV,#bAddBlock,[data-delv],[data-delblock],#bDtStart,#bDtAdd,#bDtCopy,#bDtClear,[data-dtdel]').forEach(el=>el.remove());
}
let view='clients',list=[],hq='';
function renderHome(){
 chrome(false);$('#clientLine').textContent=LAN.length?'Other computers on this network: open '+LAN.join('  or  '):'';
 if(view==='users')return usersScreen().catch(fail);
 const deleted=view==='deleted';
 $('#main').innerHTML=`<div class="stack">
 <div class="sec-h"><h2>${deleted?'Deleted clients':'Clients'}</h2><div class="right">
  ${deleted?'<button class="btn" data-go="clients">Back to clients</button>':`
  ${canEdit()?'<button class="btn" id="sSample">Add example client</button><button class="btn" id="sImport">Import client file</button><button class="btn pri" id="sNew">New client</button>':''}
  ${isAdmin()?'<button class="btn" data-go="users">Users</button><button class="btn" data-go="deleted">Deleted</button><a class="btn" href="/api/backup">Download backup</a>':''}`}
 </div></div>
 <input type="file" id="sFile" accept=".json,.zip" hidden>
 <div class="filters"><input type="text" id="hq" placeholder="Search name, PAN or GSTIN" value="${esc(hq)}"></div>
 <div id="hlist">${clientTable()}</div></div>`;
}
function clientTable(){
 const q=hq.toLowerCase(),deleted=view==='deleted';
 const rows=list.filter(c=>!q||[c.name,c.pan,c.gstin].join(' ').toLowerCase().includes(q));
 if(!rows.length)return`<div class="tw"><div class="empty">${list.length?'No client matches the search.':deleted?'Nothing deleted.':'No clients yet. Use “New client”, or import a client file saved from the old HTML register.'}</div></div>`;
 return`<div class="tw"><table class="t"><thead><tr><th>Client</th><th>PAN</th><th>Status</th><th class="n">Assets</th><th class="n">Documents</th><th>Last saved</th><th></th></tr></thead><tbody>${rows.map(c=>`<tr ${deleted?'':`class="click" data-client="${c.id}"`}><td>${esc(c.name||'Unnamed client')}</td><td>${esc(c.pan)}</td><td>${esc(c.status)}</td><td class="n">${c.assets}</td><td class="n">${c.files}</td><td>${when(c.updated_at)} · ${esc(c.updated_by)}</td><td>${deleted?`<button class="btn" data-restore="${c.id}">Restore</button>`:isAdmin()?`<button class="btn danger" data-delclient="${c.id}">Delete</button>`:''}</td></tr>`).join('')}</tbody></table></div>`;
}
async function goHome(v='clients'){
 if(ui.cid){await flush();if(ui.dirty){toast('Changes are not saved yet. Please wait.');return}}
 view=v;ui.cid=null;ui.draft=null;ui.pending=[];
 if(v!=='users')list=await api('/api/clients'+(v==='deleted'?'?deleted=1':''));
 renderHome();
}
async function openClient(cid,tab){
 const c=await api('/api/clients/'+cid);
 ui.cid=cid;state=normalize(c.state);base=clone(state);rev=c.rev;files=c.files;filesStamp='';
 Object.assign(ui,{tab:tab||(state.assets.length?'assets':'client'),draft:null,fy:null,q:'',cls:'',st:'all',allYears:false,dirty:false,pending:[]});
 ui.ar={type:'asset',asset:'',group:'all',asOn:'',detail:false};
 render();window.scrollTo(0,0);
}
async function newClient(s){const r=await api('/api/clients',{method:'POST',json:{state:s}});await openClient(r.id,s.sample?'assets':'client')}

async function usersScreen(){
 const us=await api('/api/users');if(view!=='users'||ui.cid)return;
 const roles=[['admin','Admin'],['staff','Staff'],['viewer','View only']];
 $('#main').innerHTML=`<div class="stack"><div class="sec-h"><h2>Users</h2><span class="sub">Admin manages users, deletes clients and takes backups. Staff can add and edit. View only can read and print.</span><div class="right"><button class="btn" data-go="clients">Back to clients</button></div></div>
 <div class="tw"><table class="t"><thead><tr><th>User name</th><th>Role</th><th>Active</th><th>New password</th><th></th></tr></thead><tbody>${us.map(u=>`<tr><td>${esc(u.username)}</td><td><select id="ur_${u.id}">${opt(roles,u.role)}</select></td><td><input type="checkbox" id="ua_${u.id}"${u.active?' checked':''}></td><td><input type="password" id="up_${u.id}" placeholder="leave blank to keep" autocomplete="new-password"></td><td><button class="btn" data-saveuser="${u.id}">Save</button></td></tr>`).join('')}</tbody></table></div>
 <div class="panel"><div class="ctl"><label class="fld"><span>New user name</span><input type="text" id="nu_name" autocomplete="off"></label><label class="fld"><span>Password (6 or more)</span><input type="password" id="nu_pw" autocomplete="new-password"></label><label class="fld"><span>Role</span><select id="nu_role">${opt(roles,'staff')}</select></label><button class="btn pri" id="sAddUser">Add user</button></div></div></div>`;
}
async function historyScreen(){
 await flush();const h=await api('/api/clients/'+ui.cid+'/history');
 ui.draft=null;
 $('#main').innerHTML=`<div class="stack"><div class="sec-h"><h2>Saved versions</h2><span class="sub">Latest first. Only an admin can restore.</span><div class="right"><button class="btn" id="sBack">Back</button></div></div>
 <div class="tw"><table class="t"><thead><tr><th>Saved on</th><th>By</th><th class="n">Assets</th><th></th></tr></thead><tbody>${h.map((v,i)=>`<tr><td>${when(v.saved_at)}</td><td>${esc(v.saved_by)}</td><td class="n">${v.assets}</td><td>${i===0?'Current':isAdmin()?`<button class="btn" data-version="${v.id}">Restore</button>`:''}</td></tr>`).join('')}</tbody></table></div></div>`;
}
function showAuth(setup,local){
 ui.cid=null;ui.dirty=false;chrome(false);$('#clientLine').textContent='';
 if(setup&&!local){$('#main').innerHTML='<div class="auth"><div class="panel">First-time setup: create the admin login on the main computer (the server), then log in here.</div></div>';return}
 $('#main').innerHTML=`<div class="auth"><form class="panel" id="authForm" data-setup="${setup?1:''}"><h2>${setup?'Create the admin login':'Log in'}</h2>
 <label class="fld"><span>User name</span><input type="text" id="au_name" autocomplete="username" required></label>
 <label class="fld"><span>Password${setup?' (6 or more characters)':''}</span><input type="password" id="au_pw" autocomplete="${setup?'new-password':'current-password'}" required></label>
 <button class="btn pri" type="submit">${setup?'Create and continue':'Log in'}</button></form></div>`;
 $('#au_name').focus();
}
function passwordScreen(){
 const d=document.createElement('dialog');d.className='panel';
 d.innerHTML=`<form method="dialog" style="display:flex;flex-direction:column;gap:10px;width:280px"><h3>Change password</h3><label class="fld"><span>Current password</span><input type="password" id="pw_old"></label><label class="fld"><span>New password</span><input type="password" id="pw_new"></label><div><button class="btn pri" value="ok">Change</button> <button class="btn" value="">Cancel</button></div></form>`;
 d.addEventListener('close',async()=>{if(d.returnValue==='ok'){try{await api('/api/password',{method:'POST',json:{old:d.querySelector('#pw_old').value,new:d.querySelector('#pw_new').value}});toast('Password changed')}catch(e){fail(e)}}d.remove()});
 document.body.appendChild(d);d.showModal();
}

/* ---------- events ---------- */
document.addEventListener('submit',async e=>{
 if(e.target.id!=='authForm')return;e.preventDefault();
 try{await api(e.target.dataset.setup?'/api/setup':'/api/login',{method:'POST',json:{username:$('#au_name').value,password:$('#au_pw').value}});await boot()}catch(x){fail(x)}
});
document.addEventListener('click',e=>{if(e.target.closest('a[data-stop]'))e.stopPropagation()},true);
document.addEventListener('click',async e=>{
 const t=e.target.closest('button,[data-client]');if(!t)return;const d=t.dataset;
 try{
  if(d.delclient)return armed(t,async()=>{try{await api('/api/clients/'+d.delclient,{method:'DELETE'});await goHome();toast('Client moved to Deleted')}catch(x){fail(x)}});
  if(d.restore){await api('/api/clients/'+d.restore+'/restore',{method:'POST'});return goHome()}
  if(d.client)return await openClient(d.client);
  if(d.go)return await goHome(d.go);
  if(d.delfile)return armed(t,async()=>{try{const r=await api('/api/files/'+d.delfile,{method:'DELETE'});files=r.files;filesStamp='';refreshAttachments()}catch(x){fail(x)}});
  if(d.delpend!==undefined){ui.pending.splice(+d.delpend,1);return refreshAttachments()}
  if(d.version)return armed(t,async()=>{try{await api(`/api/clients/${ui.cid}/history/${d.version}`,{method:'POST'});await openClient(ui.cid);toast('Version restored')}catch(x){fail(x)}});
  if(d.saveuser){const i=d.saveuser;await api('/api/users/'+i,{method:'POST',json:{role:$('#ur_'+i).value,active:$('#ua_'+i).checked,password:$('#up_'+i).value}});toast('User saved');return}
  switch(t.id){
   case'sHome':return await goHome();
   case'sNew':return await newClient(blankState());
   case'sSample':return await newClient(sampleState());
   case'sImport':return $('#sFile').click();
   case'sExport':await flush();location.href='/api/clients/'+ui.cid+'/export';return;
   case'sHistory':return await historyScreen();
   case'sBack':return render();
   case'sPassword':return passwordScreen();
   case'sLogout':await flush();await api('/api/logout',{method:'POST'});ME=null;return showAuth(false);
   case'sAddUser':await api('/api/users',{method:'POST',json:{username:$('#nu_name').value,password:$('#nu_pw').value,role:$('#nu_role').value}});toast('User added');return usersScreen();
  }
 }catch(x){fail(x)}
});
document.addEventListener('input',e=>{if(e.target.id==='hq'){hq=e.target.value;$('#hlist').innerHTML=clientTable()}});
document.addEventListener('change',async e=>{
 const el=e.target;
 if(el.id==='sFile'&&el.files[0]){const fd=new FormData();fd.append('file',el.files[0]);el.value='';
  try{const r=await api('/api/import',{method:'POST',form:fd});await openClient(r.id);toast('Client imported')}catch(x){fail(x)}}
 if(el.id==='attFile'&&el.files.length&&ui.draft){
  const kind=$('#attKind').value,list=[...el.files],aid=ui.draft.id;el.value='';
  const big=list.find(f=>f.size>25*1048576);if(big)return toast(big.name+' is larger than 25 MB');
  if(state.assets.some(a=>a.id===aid)){try{await upload(aid,kind,list);refreshAttachments();toast('Attached')}catch(x){fail(x)}}
  else{ui.pending=(ui.pending||[]).concat(list.map(file=>({file,kind})));refreshAttachments()}
 }
});

/* ---------- boot ---------- */
async function boot(){
 state=blankState();ui.cid=null;
 try{
  const m=await api('/api/me');ME=m.user;KINDS=m.kinds;LAN=m.lan;
  if(!ME)return showAuth(m.setup,m.local);
  await goHome();
 }catch(e){$('#main').innerHTML=`<div class="auth"><div class="panel">${esc(e.message)}</div></div>`}
}
boot();
