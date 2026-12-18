"use strict";
/* ---------- Import from Excel / photo ---------- */
const FIELD_SYN={
 due:["due date","due on","next due","last date","renewal date","expiry date","date","due"],
 amount:["amount","bill amount","amt","payable","premium","total","rs","₹"],
 repeat:["repeats","repeat","frequency","freq","recurrence","cycle"],
 cat:["type","category","cat","kind"],
 link:["link","url","website","pay link"],
 notes:["notes","note","remarks","details","reference","policy no","consumer no"],
 title:["title","name","bill name","bill","item","description","particulars","payment","purpose"]};
const MONTHS=["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"];
function normHead(s){return String(s==null?"":s).trim().toLowerCase().replace(/\s+/g," ")}
function mapHeaders(heads){
 const map={},used=new Set();const hs=heads.map(normHead);
 for(const pass of[0,1])for(const f of Object.keys(FIELD_SYN)){if(map[f]!=null)continue;
  hs.forEach((h0,i)=>{if(map[f]!=null||used.has(i)||!h0)return;
   const hit=FIELD_SYN[f].some(s=>pass===0?h0===s:(s.length>=4&&h0.includes(s)));
   if(hit){map[f]=i;used.add(i)}})}
 return map}
function guessCat(text){
 const t=String(text||"").toLowerCase();
 if(CATS[t])return t;
 for(const k in CATS)if(CATS[k][1].toLowerCase()===t)return k;
 const R=[["gst",/gst|gstr/],["tds",/tds|income.?tax|itr|advance tax|tax return/],["pf",/\bpf\b|esic|epf|salary|staff|labou?r/],
  ["vehicle",/\bcar\b|bike|scooter|vehicle|puc|motor|two.?wheeler|fastag|four.?wheeler/],
  ["insurance",/insurance|premium|\blic\b|policy|mediclaim|health|term plan/],
  ["property",/property|house tax|municipal|nagar nigam|nigam|\brmc\b/],
  ["school",/school|tuition|college|education|\bfees?\b/],
  ["loan",/\bemi\b|loan|credit card/],
  ["utility",/electric|power|cspdcl|wi-?fi|broadband|internet|water|gas|mobile|recharge|dth|postpaid|bill/]];
 for(const[k,re]of R)if(re.test(t))return k;
 return "other"}
function guessRepeat(v,cat){
 const t=String(v||"").toLowerCase().trim();
 if(!t)return "none";
 if(/one|none|once|no/.test(t)&&!/month|year|quarter/.test(t))return "none";
 if(/half|6|semi/.test(t))return "halfyearly";
 if(/quarter|3/.test(t))return "quarterly";
 if(/month/.test(t))return "monthly";
 if(/year|annual/.test(t))return "yearly";
 return "none"}
function toDate(v){
 if(v==null||v==="")return null;
 if(v instanceof Date&&!isNaN(v))return fmt(new Date(v.getFullYear(),v.getMonth(),v.getDate()));
 if(typeof v==="number"){if(v>20000&&v<80000&&typeof XLSX!=="undefined"){const p=XLSX.SSF.parse_date_code(v);if(p)return p.y+"-"+pad(p.m)+"-"+pad(p.d)}return null}
 const s=String(v).trim();let m;
 if((m=s.match(/^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})/)))return ok(+m[1],+m[2],+m[3]);
 if((m=s.match(/^(\d{1,2})[-\/.](\d{1,2})[-\/.](\d{2,4})/)))return ok(+m[3]<100?2000+ +m[3]:+m[3],+m[2],+m[1]);
 if((m=s.match(/^(\d{1,2})[\s\-,]*([A-Za-z]{3,})[\s\-,]*(\d{2,4})/))){const mi=MONTHS.indexOf(m[2].slice(0,3).toLowerCase());if(mi>=0)return ok(+m[3]<100?2000+ +m[3]:+m[3],mi+1,+m[1])}
 return null}
function ok(y,m,d){const dt=new Date(y,m-1,d);return dt.getFullYear()===y&&dt.getMonth()===m-1&&dt.getDate()===d?y+"-"+pad(m)+"-"+pad(d):null}
function toAmount(v){if(v==null||v==="")return "";const n=parseFloat(String(v).replace(/[₹,\s]|rs\.?/gi,""));return isNaN(n)?"":String(n)}
function parseSheet(wb){
 const rows=[];
 for(const name of wb.SheetNames){
  const ws=wb.Sheets[name];const grid=XLSX.utils.sheet_to_json(ws,{header:1,raw:true,defval:""});
  const hi=grid.findIndex(r=>r.filter(c=>String(c).trim()!=="").length>=2);if(hi<0)continue;
  const map=mapHeaders(grid[hi]);if(map.title==null||map.due==null)continue;
  for(let r=hi+1;r<grid.length;r++){const row=grid[r];if(row.every(c=>String(c).trim()===""))continue;
   const g=f=>map[f]==null?"":row[map[f]];
   const title=String(g("title")).trim();const due=toDate(g("due"));
   const typeText=String(g("cat")).trim();
   const cat=guessCat(typeText||title);
   const rowObj={title,cat,due,amount:toAmount(g("amount")),repeat:guessRepeat(g("repeat")),notes:String(g("notes")).trim(),link:safeUrl(String(g("link")).trim()),tentative:false};
   if(!title)rowObj.err="No title";else if(!due)rowObj.err="Date not understood: "+String(g("due"));
   rows.push(rowObj)}
  }
 return rows}
function setModal(...kids){const m=$("#modal");m.hidden=false;m.replaceChildren(h("div",{class:"modal"},h("div",{class:"sheet"},...kids)))}
function previewRows(rows,source){
 if(!rows.length){setModal(h("h3",null,"Nothing found"),h("p",{class:"sub"},"No dues could be read from "+source+". For Excel, the first row needs headings such as Title and Due Date. Download the template from Tools."),h("div",{class:"btns"},h("button",{onclick:closeModal},"Close")));return}
 const have=new Set(items.filter(i=>!i.done).map(i=>i.title.toLowerCase()+"|"+i.due));
 const sel=rows.map(r=>{r.dup=r.due&&have.has(r.title.toLowerCase()+"|"+r.due);return h("input",{type:"checkbox",checked:!r.err&&!r.dup,disabled:!!r.err})});
 const list=rows.map((r,i)=>h("label",{class:"chk",style:"color:inherit;font-size:16px;margin:0"},sel[i],h("span",null,
  h("b",null,CATS[r.cat][0]+" "+(r.title||"(no title)")),
  h("div",{class:"sub"},(r.due?nice(r.due):"no date")+" · "+REPEATS[r.repeat]+(r.amount?" · "+inr(r.amount):"")+(r.tentative?" · ⚠ date not found, set it later":"")),
  r.notes?h("div",{class:"sub"},r.notes):null,
  r.err?h("div",{class:"sub",style:"color:var(--bad)"},"Skipped: "+r.err):null,
  r.dup?h("div",{class:"sub",style:"color:var(--warn)"},"Already in your list"):null)));
 setModal(h("h3",null,"Found "+rows.length+" due"+(rows.length>1?"s":"")),h("p",{class:"sub"},"From "+source+". Untick any you do not want, then add. You can edit each one afterwards."),...list,
  h("div",{class:"btns"},h("button",{class:"pri",onclick:()=>{let n=0;rows.forEach((r,i)=>{if(!sel[i].checked||r.err)return;
     const due=r.due||fmt(new Date(midnight().getTime()+30*864e5));
     persist({id:uuid(),title:r.title,cat:r.cat,due,anchor:parse(due).getDate(),amount:r.amount||"",repeat:r.repeat,notes:r.notes||"",link:r.link||"",tentative:!!r.tentative,paid:[]});n++});
    closeModal();tab="all";render()}},"Add selected"),h("button",{onclick:closeModal},"Cancel")))}
function pickFiles(accept,multiple,cb){
 const i=h("input",{type:"file",accept,multiple:!!multiple,style:"display:none"});
 i.addEventListener("change",()=>{if(i.files&&i.files.length)cb([...i.files])});document.body.append(i);i.click();setTimeout(()=>i.remove(),120000)}
function importExcel(){
 if(typeof XLSX==="undefined"){showText("Excel reader not loaded","The Excel reader could not load (no internet?). Try again, or use the Add button.");return}
 pickFiles(".xlsx,.xls,.csv",false,async fs=>{
  try{const buf=await fs[0].arrayBuffer();const wb=XLSX.read(buf,{type:"array"});previewRows(parseSheet(wb),"“"+fs[0].name+"”")}
  catch(e){showText("Could not read the file","This file could not be opened. Save it as .xlsx or .csv and try again.")}})}
const SAMPLE_ERR={not_granted:"Claude access was not allowed, so photos cannot be read.",rate_limited:"Too many requests or your usage limit is reached. Try again later.",session_expired:"Please sign in again and retry.",image_rejected:"That image could not be used. Try a clearer JPEG or PNG photo.",refused:"The photo could not be processed. Try a clearer one.",invalid_json:"The bill could not be read clearly. Try a sharper, well-lit photo.",images_unavailable:"Photo reading is not available in this view."};
async function importPhoto(){
 let sample=null,lim=null;
 try{sample=await claude.use("sample");lim=sample&&await sample.limits()}catch(e){}
 if(!sample||!lim||!lim.images){showText("Photo reading unavailable","Photo reading works only when this app is opened inside Claude with Claude access allowed. Excel import still works.");return}
 pickFiles("image/*",true,async fs=>{
  const files=fs.slice(0,lim.images.maxCount);
  const ctl=new AbortController();
  setModal(h("h3",null,"Reading "+files.length+" photo"+(files.length>1?"s":"")+"…"),h("p",{class:"sub"},"This can take up to a minute."),h("div",{class:"btns"},h("button",{onclick:()=>{ctl.abort();closeModal()}},"Cancel")));
  const prompt="Today is "+fmt(midnight())+". The attached image(s) are Indian bills, insurance premium notices, fee receipts, tax challans or payment reminders. Extract every separate payment that is due. Reply with only a JSON array of objects: {\"title\": short name including the provider, e.g. \"Electricity bill\" or \"Car insurance renewal\", \"type\": one of gst|tds|pf|insurance|vehicle|property|school|utility|loan|other, \"due\": \"YYYY-MM-DD\" the due or last date printed (null if not visible), \"amount\": number in rupees payable (null if not visible), \"repeat\": one of none|monthly|quarterly|halfyearly|yearly (utilities monthly, insurance and property tax yearly unless the document says otherwise), \"notes\": \"policy, consumer, property or vehicle number if printed, else empty string\"}. Use only what is printed; use null when unsure and never guess numbers or dates. If the image has no bill or due, reply [].";
  try{
   let arr=await sample.json(prompt,{images:files,signal:ctl.signal});
   if(!Array.isArray(arr))arr=[];
   const rows=arr.slice(0,30).map(o=>{o=o||{};const title=String(o.title||"").trim();const due=toDate(o.due);const cat=CATS[o.type]?o.type:guessCat(title);
    return{title,cat,due,amount:toAmount(o.amount),repeat:REPEATS[o.repeat]?o.repeat:guessRepeat(o.repeat),notes:String(o.notes||"").trim(),link:"",tentative:!due,err:title?"":"No title"}});
   previewRows(rows,files.length+" photo"+(files.length>1?"s":""));
  }catch(e){if(e&&e.code==="cancelled")return;showText("Could not read the photo",SAMPLE_ERR[e&&e.code]||"Something went wrong reading the photo. Try again.")}})}
async function downloadTemplate(){
 if(typeof XLSX==="undefined"){showText("Excel writer not loaded","Could not load the Excel library. Try again.");return}
 const wb=XLSX.utils.book_new();
 const data=[["Title","Type","Due Date","Amount","Repeats","Notes","Link"],
  ["Electricity bill","Utility","2027-01-15",1850,"Monthly","Consumer no. 1234567890",""],
  ["Car insurance renewal","Car / Bike","2027-02-10",18500,"Yearly","Policy no. P/12345",""]];
 const ws=XLSX.utils.aoa_to_sheet(data);ws["!cols"]=[{wch:34},{wch:22},{wch:14},{wch:12},{wch:14},{wch:34},{wch:30}];
 XLSX.utils.book_append_sheet(wb,ws,"Dues");
 const help=[["Column","What to enter"],["Title","Name of the due (required)"],["Type","GST, TDS / Income tax, PF / ESIC / Staff, Insurance premium, Car / Bike, Property tax, Child education, Electricity / Water / WiFi, EMI / Loan, Other. If blank the app guesses from the Title."],["Due Date","Next date to pay, like 2027-01-15 or 15/01/2027 (required)"],["Amount","Rupees, numbers only (optional)"],["Repeats","One time, Monthly, Every 3 months, Every 6 months, Yearly"],["Notes","Policy number, consumer number, property ID"],["Link","Payment website starting with https:// (optional)"]];
 const w2=XLSX.utils.aoa_to_sheet(help);w2["!cols"]=[{wch:12},{wch:100}];XLSX.utils.book_append_sheet(wb,w2,"How to fill");
 const out=XLSX.write(wb,{bookType:"xlsx",type:"array"});
 try{const dl=await claude.use("downloads");if(!dl)throw 0;await dl.save({filename:"Dues_Import_Template.xlsx",data:new Blob([out],{type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"})})}
 catch(e){showText("Download not available","The template could not be downloaded here. Use the Add button, or ask for the template file in the chat.")}}
function importCard(){
 return h("div",{class:"tool"},h("b",null,"Import from Excel or photo"),
  h("p",null,"Upload an Excel/CSV list of your dues, or photos of bills, insurance notices and fee receipts. The app reads them and sets up your dues. You review everything before it is added."),
  h("div",{class:"btns"},h("button",{class:"pri",onclick:importExcel},"📊 Upload Excel"),h("button",{class:"pri",onclick:importPhoto},"📷 Upload bill photo"),h("button",{onclick:downloadTemplate},"Get Excel template")))}
