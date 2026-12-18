
/* ---------- constants ---------- */
const CLASSES=['Land — freehold','Land — leasehold','Buildings','Plant & Machinery','Furniture & Fixtures','Vehicles','Office Equipment','Computers','Electrical Installations','Intangible Assets — Software','Intangible Assets — Others','Other Assets'];
const CLASS_BLOCK={'Buildings':'b2','Plant & Machinery':'b4','Furniture & Fixtures':'b3','Vehicles':'b5','Office Equipment':'b4','Computers':'b7','Electrical Installations':'b3','Intangible Assets — Software':'b7','Intangible Assets — Others':'b9','Other Assets':'b4'};
const SCH2=[['Buildings — factory',30],['Buildings — other than factory (RCC frame)',60],['Buildings — other than RCC frame',30],['Fences, wells, tube wells',5],['Roads — carpeted (RCC)',10],['Plant & machinery — general',15],['Plant & machinery — continuous process plant',25],['Furniture & fittings — general',10],['Furniture — hotels, schools, hostels etc.',8],['Motor cars, motor cycles — general',8],['Motor cycles, scooters, mopeds',10],['Motor buses, lorries, cars, taxis — hire business',6],['Motor buses, lorries — other than hire',8],['Office equipment',5],['Computers — end-user devices',3],['Computers — servers & networks',6],['Electrical installations & equipment',10],['Laboratory equipment — general',10]];
const BLOCKS_DEFAULT=[
 {id:'b1',name:'Building — residential',rate:5},
 {id:'b2',name:'Building — other than residential',rate:10},
 {id:'b3',name:'Furniture & fittings (incl. electrical fittings)',rate:10},
 {id:'b4',name:'Plant & machinery — general',rate:15},
 {id:'b5',name:'Motor cars (other than hire business)',rate:15},
 {id:'b6',name:'Motor buses, lorries, taxis — hire business',rate:30},
 {id:'b7',name:'Computers incl. computer software',rate:40},
 {id:'b8',name:'Energy saving / renewable energy / pollution control',rate:40},
 {id:'b9',name:'Intangible assets (know-how, patents, licences etc.)',rate:25}
];
const INELIG=['Payment above Rs 10,000 other than a/c payee cheque / bank — s.43(1) 6th proviso','Asset not used for business or profession','Deduction claimed u/s 35 (scientific research)','Deduction claimed u/s 35AD','Goodwill — not a depreciable asset (s.32(1) Expl. 3)','Land — not a depreciable asset','Other'];
const MODES=['Sale','Scrapped','Discarded','Lost / theft','Destroyed','Transferred to other unit','Exchanged'];
const STATUSES=['Company','LLP','Partnership firm','Proprietorship','Trust / Society','AOP / BOI','Individual / HUF','Other'];

/* fields of an asset: [key,label,type,opts] type: t text, d date, a amount, n number, c check, s select, ta textarea */
const FORM=[
 {t:'Identification',f:[['code','Asset code / tag no.','t'],['desc','Description','t',{w:2}],['assetClass','Asset class (Schedule III head)','s',{o:'CLASSES'}],['make','Make','t'],['model','Model','t'],['serial','Serial / chassis / engine no.','t'],['qty','Quantity','n'],['unit','Unit','t']]},
 {t:'Acquisition & cost',f:[['supplier','Supplier name','t',{w:2}],['supplierGstin','Supplier GSTIN','t'],['invoiceNo','Invoice no.','t'],['invoiceDate','Invoice date','d'],['poRef','PO / other reference','t'],['acqDate','Date of acquisition','d'],['putToUse','Date put to use','d'],['basic','Purchase price (basic)','a'],['duties','Non-refundable duties / taxes','a'],['freight','Freight & handling','a'],['install','Installation / trial run','a'],['borrowing','Borrowing cost capitalised','a'],['otherCost','Other directly attributable cost','a'],['forex','Forex difference capitalised (s.43A)','a'],['gst','GST on invoice','a'],['gstItc','GST input tax credit claimed','c'],['subsidy','Subsidy / grant reduced from cost','a']]},
 {t:'Location & custody',f:[['location','Location / situation','t',{w:2}],['dept','Department / user','t'],['custodian','Custodian (person responsible)','t']]},
 {t:'Depreciation as per books',f:[['bookMethod','Method','s',{o:[['SLM','Straight line (SLM)'],['WDV','Written down value (WDV)'],['NONE','Not depreciated (land)']]}],['bookBasis','Rate basis','s',{o:[['life','Useful life (Schedule II)'],['rate','Fixed rate %']]}],['sch2','Schedule II preset','s',{o:'SCH2'}],['usefulLife','Useful life (years)','n'],['residualPct','Residual value % of cost','n'],['bookRate','Rate % (if fixed rate)','n'],['openingAccDep','Accumulated dep. at start of register','a'],['impairment','Impairment loss recognised (cumulative)','a']]},
 {t:'Income Tax',f:[['itIneligible','Not eligible for depreciation under Income-tax Act','c',{w:2}],['itIneligibleReason','Reason for ineligibility','s',{o:'INELIG',w:2}],['itBlock','Block of assets','s',{o:'BLOCKS'}],['itCost','Actual cost u/s 43(1), if different','a'],['itOpenWDV','IT WDV at register start (asset used before start FY)','a'],['addl','Eligible for additional depreciation u/s 32(1)(iia)','c',{w:2}]]},
 {t:'Title, charge & insurance',f:[['titleDeed','Title deed / registration no. & date','t',{w:2}],['titleHolder','Title held in the name of','t'],['deedLocation','Original deed kept at','t'],['charge','Charge / hypothecation','t'],['lender','Lender','t'],['leaseTerms','Lease terms (if leased)','t',{w:2}],['insurer','Insurer & policy no.','t'],['sumInsured','Sum insured','a'],['insuranceUpto','Insurance valid up to','d'],['warrantyUpto','Warranty / AMC up to','d'],['amc','AMC vendor','t']]},
 {t:'Disposal / transfer',f:[['dispDate','Date of disposal','d'],['dispMode','Mode','s',{o:'MODES'}],['saleProceeds','Sale proceeds (books)','a'],['itSaleValue','Sale value for IT block, if different','a'],['buyer','Buyer / transferee','t',{w:2}]]},
 {t:'Notes',f:[['notes','Remarks','ta',{w:2}]]}
];

/* ---------- helpers ---------- */
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const n=v=>{const x=parseFloat(String(v??'').replace(/,/g,''));return isFinite(x)?x:0};
const has=v=>v!==undefined&&v!==null&&String(v).trim()!=='';
const r0=v=>Math.round(v);
function fmt(v,pdf){if(v===null||v===undefined||v==='')return'';if(typeof v!=='number')return String(v);const r=Math.round(v);if(r===0)return pdf?'-':'–';const s=Math.abs(r).toLocaleString('en-IN');return r<0?'('+s+')':s}
const dnum=s=>{if(!s)return null;const p=String(s).split('-').map(Number);if(p.length<3||!p[0])return null;return Math.round(Date.UTC(p[0],p[1]-1,p[2])/864e5)};
const fyOf=s=>{const [y,m]=String(s).split('-').map(Number);return m>=4?y:y-1};
const fyS=y=>Math.round(Date.UTC(y,3,1)/864e5);
const fyE=y=>Math.round(Date.UTC(y+1,2,31)/864e5);
const fyL=y=>y+'-'+String((y+1)%100).padStart(2,'0');
const dmy=s=>s?String(s).split('-').reverse().join('.'):'';
const todayISO=()=>{const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')};
const curFY=()=>fyOf(todayISO());
const uid=()=>Math.random().toString(36).slice(2,10);
const useDate=a=>a.putToUse||a.acqDate||'';
const acqD=a=>a.acqDate||a.putToUse||'';
const notUsedBy=(a,dn)=>!!useDate(a)&&dnum(useDate(a))>dn;
const nuNote=(a,y)=>'Not put to use till 31.03.'+(y+1)+' (put to use on '+dmy(useDate(a))+'); no depreciation provided';

/* ---------- state ---------- */
let state, ui={ar:{type:'asset',asset:'',group:'all',asOn:'',detail:false},tab:'assets',fy:null,draft:null,q:'',cls:'',st:'all',allYears:false,dirty:false,rep:{summary:true,register:true,disposals:true,it:true,itAsset:true,itInel:true,itAdds:true,particulars:true,dt:false}};

function blankClient(){return{name:'',pan:'',gstin:'',status:'Proprietorship',address:'',startFY:curFY()-1,newRegime:false,addlRate:20,preparedBy:'',defaultBookMethod:'SLM',itOpening:{},itCeased:{}}}
function blankState(){return{app:'FAR',version:1,savedAt:null,sample:false,client:blankClient(),blocks:JSON.parse(JSON.stringify(BLOCKS_DEFAULT)),assets:[],dt:{}}}
function blankAsset(){return{id:uid(),code:'',desc:'',assetClass:'Plant & Machinery',qty:1,unit:'Nos',gstItc:true,bookMethod:(state&&state.client.defaultBookMethod)||'SLM',bookBasis:'life',usefulLife:15,residualPct:5,itBlock:'b4',addl:false,verifications:[]}}

function sampleState(){
 const s=blankState();s.sample=true;
 Object.assign(s.client,{name:'Sample Marbles (example data)',pan:'ABCPS1234K',gstin:'08ABCPS1234K1Z5',status:'Proprietorship',address:'F-12, MIA, Alwar (Raj.)',startFY:2024,preparedBy:'Example — replace with firm name',itOpening:{b2:1650000,b3:120000,b4:380000,b7:25000}});
 const A=(o)=>Object.assign(blankAsset(),o);
 s.assets=[
  A({code:'FA-001',desc:'Factory shed — RCC structure',assetClass:'Buildings',acqDate:'2018-06-01',putToUse:'2018-06-01',basic:2400000,gstItc:true,bookMethod:'SLM',usefulLife:30,openingAccDep:443000,itBlock:'b2',location:'Plot F-12, MIA Alwar',dept:'Factory',custodian:'Owner',itOpenWDV:1650000,titleDeed:'Lease deed RIICO no. 4512 dt 12.03.2017',titleHolder:'Proprietor',deedLocation:'Office locker',charge:'Equitable mortgage',lender:'State Bank of India',insurer:'New India Assurance 31230011',sumInsured:3000000,insuranceUpto:'2027-03-31',verifications:[{date:'2025-03-28',by:'Manager',status:'Found',remarks:''}]}),
  A({code:'FA-002',desc:'Office furniture — tables, chairs, racks',assetClass:'Furniture & Fixtures',acqDate:'2021-04-10',putToUse:'2021-04-10',basic:185000,bookMethod:'SLM',usefulLife:10,openingAccDep:52700,itBlock:'b3',location:'Office',dept:'Admin',custodian:'Accountant',verifications:[{date:'2025-03-28',by:'Manager',status:'Found',remarks:''}]}),
  A({code:'FA-003',desc:'Gang saw marble cutting machine',assetClass:'Plant & Machinery',make:'Jai Ambe',model:'GS-48',serial:'JA-2407-118',supplier:'Jai Ambe Engineering Works',supplierGstin:'24AAKFJ5521L1ZP',invoiceNo:'JAE/24-25/112',invoiceDate:'2024-07-08',acqDate:'2024-07-08',putToUse:'2024-07-15',basic:1850000,freight:42000,install:65000,gst:351000,gstItc:true,bookMethod:'SLM',usefulLife:15,itBlock:'b4',addl:true,location:'Plant shed',dept:'Production',custodian:'Plant supervisor',charge:'Hypothecated',lender:'State Bank of India',insurer:'New India Assurance 31230011',sumInsured:2000000,insuranceUpto:'2027-03-31',warrantyUpto:'2026-07-14',verifications:[{date:'2025-03-28',by:'Manager',status:'Found',remarks:''},{date:'2026-03-30',by:'Manager',status:'Found',remarks:'In use'}]}),
  A({code:'FA-004',desc:'Motor car — Maruti Ciaz Zeta',assetClass:'Vehicles',make:'Maruti Suzuki',model:'Ciaz Zeta',serial:'RJ02 CB 4471',supplier:'Alwar Motors Pvt Ltd',invoiceNo:'AM/1874',invoiceDate:'2024-05-02',acqDate:'2024-05-02',putToUse:'2024-05-02',basic:980000,gst:274400,gstItc:false,bookMethod:'WDV',usefulLife:8,itBlock:'b5',location:'Office',dept:'Admin',custodian:'Proprietor',charge:'Hypothecated',lender:'HDFC Bank',insurer:'ICICI Lombard 3001/2234',sumInsured:1050000,insuranceUpto:'2026-05-01',verifications:[{date:'2026-03-30',by:'Manager',status:'Found',remarks:''}]}),
  A({code:'FA-005',desc:'Desktop computers (3 nos)',assetClass:'Computers',qty:3,make:'Dell',model:'Vostro 3020',supplier:'Shiv Computers',invoiceNo:'SC/25-26/391',invoiceDate:'2025-11-10',acqDate:'2025-11-10',putToUse:'2025-11-10',basic:156000,gst:28080,gstItc:true,bookMethod:'SLM',usefulLife:3,itBlock:'b7',location:'Office',dept:'Accounts',custodian:'Accountant',warrantyUpto:'2028-11-09',verifications:[{date:'2026-03-30',by:'Manager',status:'Found',remarks:''}]}),
  A({code:'FA-007',desc:'Generator set 15 kVA (paid in cash)',assetClass:'Plant & Machinery',make:'Kirloskar',supplier:'Local dealer',invoiceNo:'LD/88',invoiceDate:'2025-06-12',acqDate:'2025-06-12',putToUse:'2025-06-20',basic:68000,bookMethod:'SLM',usefulLife:15,itBlock:'b4',itIneligible:true,itIneligibleReason:'Payment above Rs 10,000 other than a/c payee cheque / bank — s.43(1) 6th proviso',location:'Plant shed',custodian:'Plant supervisor'}),
  A({code:'FA-008',desc:'Hydraulic press — installed after year end',assetClass:'Plant & Machinery',make:'Bhagwati',supplier:'Bhagwati Hydraulics',invoiceNo:'BH/25-26/402',invoiceDate:'2026-03-20',acqDate:'2026-03-20',putToUse:'2026-05-10',basic:450000,gst:81000,gstItc:true,bookMethod:'SLM',usefulLife:15,itBlock:'b4',location:'Plant shed',custodian:'Plant supervisor'}),
  A({code:'FA-006',desc:'Laser printer',assetClass:'Computers',make:'HP',model:'M233',supplier:'Shiv Computers',invoiceNo:'SC/24-25/210',invoiceDate:'2024-09-01',acqDate:'2024-09-01',putToUse:'2024-09-01',basic:42000,gst:7560,gstItc:true,bookMethod:'SLM',usefulLife:3,itBlock:'b7',location:'Office',dept:'Accounts',custodian:'Accountant',dispDate:'2025-08-20',dispMode:'Sale',saleProceeds:15000,buyer:'Local dealer (cash memo 77)'})
 ];
 s.dt={'2025':{base:30,sc:0,cess:4,items:[{desc:'Disallowance u/s 43B — bonus unpaid at year end',type:'DTA',open:0,close:45000,rec:true},{desc:'Provision for gratuity',type:'DTA',open:120000,close:150000,rec:true}]}};
 return s;
}

function normalize(s){
 const b=blankState();
 s=Object.assign(b,s||{});s.client=Object.assign(blankClient(),s.client||{});
 s.client.itOpening=s.client.itOpening||{};s.client.itCeased=s.client.itCeased||{};
 s.client.startFY=parseInt(s.client.startFY)||curFY()-1;
 if(!Array.isArray(s.blocks)||!s.blocks.length)s.blocks=JSON.parse(JSON.stringify(BLOCKS_DEFAULT));
 s.assets=(s.assets||[]).map(a=>Object.assign({verifications:[]},a,{id:a.id||uid()}));
 s.dt=(s.dt&&typeof s.dt==='object')?s.dt:{};
 return s;
}
/* ---------- computations ---------- */
function bookCost(a){return Math.max(0,n(a.basic)+n(a.duties)+n(a.freight)+n(a.install)+n(a.borrowing)+n(a.otherCost)+n(a.forex)+(a.gstItc?0:n(a.gst))-n(a.subsidy))}
function taxCost(a){return has(a.itCost)?n(a.itCost):bookCost(a)}
function bookRate(a){
 if(a.bookMethod==='NONE')return 0;
 if(a.bookBasis==='rate')return n(a.bookRate)/100;
 const life=n(a.usefulLife);if(!life)return 0;
 const res=n(a.residualPct)/100;
 if(a.bookMethod==='WDV'){return 1-Math.pow(Math.max(res,0.0001),1/life)}
 return (1-res)/life;
}
function rateLabel(a){
 if(a.bookMethod==='NONE')return'—';
 const r=bookRate(a)*100;
 if(a.bookBasis==='rate')return a.bookMethod+' '+r.toFixed(2)+'%';
 return a.bookMethod+' '+r.toFixed(2)+'% ('+n(a.usefulLife)+'y)';
}
function maxFY(){let m=Math.max(curFY(),state.client.startFY);for(const a of state.assets){const u=useDate(a);if(u)m=Math.max(m,fyOf(u));if(a.dispDate)m=Math.max(m,fyOf(a.dispDate))}return m}
const FUTURE_YEARS=25;
function fyList(){const l=[];for(let y=state.client.startFY;y<=maxFY()+FUTURE_YEARS;y++)l.push(y);return l}

/* asset-wise book schedule for year y, or null when asset not held in y */
function bookRow(a,y){
 const u=useDate(a),aq=acqD(a);if(!u||!aq)return null;
 const start=state.client.startFY,uy=fyOf(dnum(aq)<=dnum(u)?aq:u),pre=uy<start;
 if(uy>y||y<start)return null;
 const cost=bookCost(a),res=a.bookBasis==='rate'?0:cost*n(a.residualPct)/100,r=bookRate(a);
 const dd=a.dispDate?dnum(a.dispDate):null;
 let acc=pre?n(a.openingAccDep):0,row=null;
 for(let k=Math.max(uy,start);k<=y;k++){
  if(dd!==null&&dd<fyS(k))return null;
  const isAdd=!pre&&k===uy,disp=dd!==null&&dd<=fyE(k);
  const s=Math.max(fyS(k),dnum(u)),e=disp?dd:fyE(k),days=Math.max(0,e-s+1),yd=fyE(k)-fyS(k)+1;
  const room=Math.max(0,cost-res-acc-n(a.impairment));
  let dep=a.bookMethod==='WDV'?(cost-acc-n(a.impairment))*r*days/yd:cost*r*days/yd;
  dep=r0(Math.max(0,Math.min(dep,room)));
  const accOpen=acc;acc+=dep;
  if(k===y){
   const openG=isAdd?0:cost;
   row={a,openG,addG:isAdd?cost:0,delG:disp?cost:0,closeG:disp?0:cost,accOpen,dep,accDel:disp?acc:0,accClose:disp?0:acc,days,
        nbvOpen:openG-accOpen,nbvClose:disp?0:cost-acc,disp,wdvSale:disp?cost-acc:0,pl:disp?n(a.saleProceeds)-(cost-acc):0,
        notUsed:dnum(u)>(disp?dd:fyE(k)),notUsedOpen:dnum(u)>=fyS(k)};
  }
 }
 return row;
}

/* IT block computation for all years up to y */
const itCache=new Map();
function itYear(y){
 const key=y+'|'+JSON.stringify([state.client,state.blocks,state.assets]);
 if(itCache.has(key))return itCache.get(key);
 if(itCache.size>200)itCache.clear();
 const c=state.client,start=c.startFY,addlR=n(c.addlRate||20)/100,AK=['opening','addMore','addLess','del','total','normal','addl','dep','closing'];
 const eligible=a=>a.itBlock&&!a.itIneligible;
 let prev={},prevA={},out=null;
 for(let k=start;k<=y;k++){
  const res={rows:[],adds:[],dels:[],assetRows:[],inelig:[]};
  for(const a of state.assets){if(!a.itIneligible)continue;const u=useDate(a);if(!u||dnum(u)>fyE(k))continue;if(a.dispDate&&dnum(a.dispDate)<fyS(k))continue;res.inelig.push(a)}
  const nextA={};
  for(const b of state.blocks){
   const rate=n(b.rate)/100;
   const opening=k===start?n(c.itOpening[b.id]):(prev[b.id]?prev[b.id].closing:0);
   let addMore=0,addLess=0,del=0,addl=0,held=0;const list=[];
   for(const a of state.assets){
    if(a.itBlock!==b.id||!eligible(a))continue;
    const u=useDate(a);if(!u)continue;const uy=fyOf(u),tc=taxCost(a),pre=uy<start;
    if(dnum(u)>fyE(k))continue;
    if(a.dispDate&&dnum(a.dispDate)<fyS(k))continue;
    const ar={a,opening:k===start?(pre?n(a.itOpenWDV):0):(prevA[a.id]||0),addMore:0,addLess:0,del:0,ad:0,days:null,half:false,sold:false};
    if(uy===k&&!pre){
     const days=fyE(k)-dnum(u)+1,half=days<180;
     if(half){addLess+=tc;ar.addLess=tc}else{addMore+=tc;ar.addMore=tc}
     const ad=(a.addl&&!c.newRegime)?tc*addlR*(half?0.5:1):0;addl+=ad;ar.ad+=ad;ar.days=days;ar.half=half;
     res.adds.push({a,b,tc,days,half,ad});
    }
    if(uy===k-1&&!pre&&a.addl&&!c.newRegime&&(fyE(k-1)-dnum(u)+1)<180){const d2=tc*addlR*0.5;addl+=d2;ar.ad+=d2}
    if(a.dispDate&&fyOf(a.dispDate)===k){const sv=has(a.itSaleValue)?n(a.itSaleValue):n(a.saleProceeds);del+=sv;ar.del=sv;ar.sold=true;res.dels.push({a,b,sv})}
    else held++;
    list.push(ar);
   }
   let total=opening+addMore+addLess-del,stcg=0,stcl=0,normal=0;
   const ceased=!!(c.itCeased[k]&&c.itCeased[k][b.id]);
   if(total<0){stcg=-total;total=0}
   if(ceased&&total>0){stcl=total;total=0}
   if(total>0){
    const ded1=Math.min(del,opening+addMore),fullBase=opening+addMore-ded1,halfBase=Math.max(0,addLess-(del-ded1));
    normal=r0(fullBase*rate+halfBase*rate/2);
    addl=r0(Math.min(addl,total-normal));
   }else addl=0;
   const closing=total-normal-addl;
   const row={b,rate:n(b.rate),opening,addMore,addLess,del,total:opening+addMore+addLess-del,normal,addl,dep:normal+addl,closing,stcg,stcl,ceased,held};
   res.rows.push(row);
   /* asset-wise notional WDV */
   const live=total>0;
   const items=list.map(ar=>{
    const tot=ar.opening+ar.addMore+ar.addLess-ar.del;
    let nm=0,ad=0,cl=0;
    if(live&&!ar.sold){nm=r0(ar.opening*rate+ar.addMore*rate+ar.addLess*rate/2);ad=r0(ar.ad);if(nm+ad>tot){ad=Math.max(0,r0(tot-nm));nm=Math.min(nm,tot)}cl=tot-nm-ad}
    if(!ar.sold)nextA[ar.a.id]=cl;
    return{a:ar.a,opening:ar.opening,addMore:ar.addMore,addLess:ar.addLess,del:ar.del,total:tot,normal:nm,addl:ad,dep:nm+ad,closing:cl,days:ar.days,half:ar.half,sold:ar.sold};
   });
   const bal={};AK.forEach(x=>bal[x]=row[x]-items.reduce((s,i)=>s+i[x],0));
   const hasBal=AK.some(x=>Math.abs(bal[x])>=1);
   if(items.length||hasBal)res.assetRows.push({b,row,items,bal:hasBal?bal:null});
  }
  prev={};res.rows.forEach(r=>prev[r.b.id]=r);prevA=nextA;out=res;
 }
 out=out||{rows:[],adds:[],dels:[],assetRows:[],inelig:[]};
 itCache.set(key,out);return out;
}

/* asset-wise IT figures for one asset in year y */
function itAssetYear(a,y){for(const g of itYear(y).assetRows){const i=g.items.find(x=>x.a.id===a.id);if(i)return i}return null}

/* ---------- table models (shared by screen and PDF) ---------- */
function bookModel(y){
 const head=[[{t:'',span:5},{t:'Gross block',span:4},{t:'Depreciation',span:4},{t:'Net block',span:2}],
  [{t:'Code'},{t:'Particulars'},{t:'Put to use'},{t:'Method / rate'},{t:'Days'},{t:'As at 01.04.'+y,n:1},{t:'Additions',n:1},{t:'Deletions',n:1},{t:'As at 31.03.'+(y+1),n:1},{t:'Up to 01.04.'+y,n:1},{t:'For the year',n:1},{t:'On deletions',n:1},{t:'Up to 31.03.'+(y+1),n:1},{t:'01.04.'+y,n:1},{t:'31.03.'+(y+1),n:1}]];
 const nu=[];const rows=[],keys=['openG','addG','delG','closeG','accOpen','dep','accDel','accClose','nbvOpen','nbvClose'];
 const grand=Object.fromEntries(keys.map(k=>[k,0]));
 const sumRow=(lbl,t,k)=>({k,c:['',lbl,'','','',...keys.map(x=>t[x])]});
 for(const cls of CLASSES){
  const rs=state.assets.filter(a=>a.assetClass===cls).map(a=>bookRow(a,y)).filter(Boolean);
  if(!rs.length)continue;
  rows.push({k:'g',c:[cls]});
  const tot=Object.fromEntries(keys.map(k=>[k,0]));
  rs.sort((p,q)=>String(p.a.code).localeCompare(String(q.a.code),undefined,{numeric:true}));
  for(const r of rs){keys.forEach(k=>{tot[k]+=r[k];grand[k]+=r[k]});if(r.notUsed)nu.push(r.a);rows.push({k:'',id:r.a.id,c:[r.a.code,r.a.desc+(r.notUsed?' — not put to use till 31.03.'+(y+1)+', no depreciation':''),dmy(useDate(r.a)),rateLabel(r.a),r.days,...keys.map(k=>r[k])]})}
  rows.push(sumRow('Total — '+cls,tot,'s'));
 }
 if(rows.length)rows.push(sumRow('Grand total',grand,'t'));
 return{title:'Asset-wise schedule of fixed assets and depreciation (as per books)',head,rows,cols:15,num:[4,5,6,7,8,9,10,11,12,13,14],note:nu.map(a=>'Note: '+(a.code?a.code+' ':'')+a.desc+' was acquired on '+dmy(acqD(a))+' and put to use on '+dmy(useDate(a))+'; depreciation not provided for FY '+fyL(y)+'.').join(' ')};
}
function summaryModel(y){
 const keys=['openG','addG','delG','closeG','accOpen','dep','accDel','accClose','nbvOpen','nbvClose'];
 const head=[[{t:'',span:1},{t:'Gross block',span:4},{t:'Depreciation',span:4},{t:'Net block',span:2}],
  [{t:'Asset class'},{t:'01.04.'+y,n:1},{t:'Additions',n:1},{t:'Deletions',n:1},{t:'31.03.'+(y+1),n:1},{t:'01.04.'+y,n:1},{t:'For the year',n:1},{t:'On deletions',n:1},{t:'31.03.'+(y+1),n:1},{t:'01.04.'+y,n:1},{t:'31.03.'+(y+1),n:1}]];
 const rows=[],g=Object.fromEntries(keys.map(k=>[k,0]));
 for(const cls of CLASSES){
  const rs=state.assets.filter(a=>a.assetClass===cls).map(a=>bookRow(a,y)).filter(Boolean);if(!rs.length)continue;
  const t=Object.fromEntries(keys.map(k=>[k,0]));rs.forEach(r=>keys.forEach(k=>{t[k]+=r[k];g[k]+=r[k]}));
  rows.push({k:'',c:[cls,...keys.map(k=>t[k])]});
 }
 if(rows.length)rows.push({k:'t',c:['Total',...keys.map(k=>g[k])]});
 return{title:'Summary by asset class (as per books)',head,rows,cols:11,num:[1,2,3,4,5,6,7,8,9,10]};
}
function disposalModel(y){
 const head=[[{t:'Code'},{t:'Particulars'},{t:'Date'},{t:'Mode'},{t:'Buyer / transferee'},{t:'Cost',n:1},{t:'Acc. dep.',n:1},{t:'WDV (books)',n:1},{t:'Sale proceeds',n:1},{t:'Profit / (loss)',n:1},{t:'Value reduced from IT block',n:1}]];
 const rows=[];
 for(const a of state.assets){if(!a.dispDate||fyOf(a.dispDate)!==y)continue;const r=bookRow(a,y);if(!r)continue;
  rows.push({k:'',id:a.id,c:[a.code,a.desc,dmy(a.dispDate),a.dispMode||'',a.buyer||'',r.delG,r.accDel,r.wdvSale,n(a.saleProceeds),r.pl,a.itBlock?(has(a.itSaleValue)?n(a.itSaleValue):n(a.saleProceeds)):'']})}
 return{title:'Assets disposed / discarded during the year',head,rows,cols:11,num:[5,6,7,8,9,10]};
}
function itModel(y){
 const d=itYear(y);
 const head=[[{t:'Block of assets'},{t:'Rate %',n:1},{t:'Opening WDV 01.04.'+y,n:1},{t:'Additions — 180 days or more',n:1},{t:'Additions — less than 180 days',n:1},{t:'Deletions (sale value)',n:1},{t:'Total',n:1},{t:'Normal depreciation',n:1},{t:'Additional dep. 32(1)(iia)',n:1},{t:'Total depreciation',n:1},{t:'Closing WDV 31.03.'+(y+1),n:1},{t:'STCG / (STCL) u/s 50',n:1}]];
 const keys=['opening','addMore','addLess','del','total','normal','addl','dep','closing'];
 const t=Object.fromEntries(keys.map(k=>[k,0]));let gain=0;
 const rows=d.rows.filter(r=>r.opening||r.addMore||r.addLess||r.del||r.closing||r.stcg||r.stcl).map(r=>{keys.forEach(k=>t[k]+=r[k]);const g=r.stcg-r.stcl;gain+=g;return{k:'',bid:r.b.id,ceased:r.ceased,held:r.held,c:[r.b.name,r.rate+'%',...keys.map(k=>r[k]),g]}});
 if(rows.length)rows.push({k:'t',c:['Total','',...keys.map(k=>t[k]),gain]});
 return{title:'Depreciation as per Income-tax Act, 1961 — FY '+fyL(y)+' (AY '+fyL(y+1)+')',head,rows,cols:12,num:[1,2,3,4,5,6,7,8,9,10,11],data:d};
}
function itAddsModel(y){
 const d=itYear(y);
 const head=[[{t:'Block'},{t:'Code'},{t:'Particulars'},{t:'Supplier / invoice'},{t:'Date put to use'},{t:'Days used in year',n:1},{t:'Actual cost',n:1},{t:'Rate applied'},{t:'Additional dep.',n:1}]];
 const rows=d.adds.map(x=>({k:'',id:x.a.id,c:[x.b.name,x.a.code,x.a.desc,[x.a.supplier,x.a.invoiceNo&&('Inv '+x.a.invoiceNo+(x.a.invoiceDate?' dt '+dmy(x.a.invoiceDate):''))].filter(Boolean).join(', '),dmy(useDate(x.a)),x.days,x.tc,x.half?'Half (< 180 days)':'Full',x.ad]}));
 if(rows.length)rows.push({k:'t',c:['Total','','','','','',d.adds.reduce((s,x)=>s+x.tc,0),'',d.adds.reduce((s,x)=>s+x.ad,0)]});
 return{title:'Additions during the year — Income-tax (Clause 18 particulars)',head,rows,cols:9,num:[5,6,8]};
}
function itAssetModel(y){
 const d=itYear(y),K=['opening','addMore','addLess','del','normal','addl','dep','closing'];
 const head=[[{t:'',span:3},{t:'WDV and additions',span:4},{t:'Depreciation',span:3},{t:'',span:1}],
  [{t:'Code'},{t:'Particulars'},{t:'Put to use'},{t:'Opening WDV 01.04.'+y,n:1},{t:'Additions 180 days or more',n:1},{t:'Additions less than 180 days',n:1},{t:'Deletions (sale value)',n:1},{t:'Normal',n:1},{t:'Additional',n:1},{t:'Total',n:1},{t:'Closing WDV 31.03.'+(y+1),n:1}]];
 const rows=[],g=Object.fromEntries(K.map(k=>[k,0]));
 for(const grp of d.assetRows){
  rows.push({k:'g',c:[grp.b.name+' — '+grp.b.rate+'%']});
  grp.items.sort((p,q)=>String(p.a.code).localeCompare(String(q.a.code),undefined,{numeric:true}));
  for(const i of grp.items)rows.push({k:'',id:i.a.id,c:[i.a.code,i.a.desc+(i.sold?' (sold '+dmy(i.a.dispDate)+')':'')+(i.half?' (half rate)':''),dmy(useDate(i.a)),...K.map(k=>i[k])]});
  if(grp.bal)rows.push({k:'',c:['','Unallocated balance in block (opening WDV not assigned to assets / residue of sold assets)','',...K.map(k=>grp.bal[k])]});
  K.forEach(k=>g[k]+=grp.row[k]);
  rows.push({k:'s',c:['','Total — '+grp.b.name,'',...K.map(k=>grp.row[k])]});
 }
 if(rows.length)rows.push({k:'t',c:['','Grand total','',...K.map(k=>g[k])]});
 return{title:'Asset-wise depreciation and WDV as per Income-tax Act — FY '+fyL(y),head,rows,cols:11,num:[3,4,5,6,7,8,9,10]};
}
function itInelModel(y){
 const d=itYear(y);
 const head=[[{t:'Code'},{t:'Particulars'},{t:'Put to use'},{t:'Cost as per books',n:1},{t:'Reason'},{t:'Status at 31.03.'+(y+1)}]];
 const rows=d.inelig.map(a=>({k:'',id:a.id,c:[a.code,a.desc,dmy(useDate(a)),bookCost(a),a.itIneligibleReason||'Not specified',a.dispDate&&dnum(a.dispDate)<=fyE(y)?'Disposed '+dmy(a.dispDate):'Held']}));
 return{title:'Assets not eligible for depreciation under the Income-tax Act',head,rows,cols:6,num:[3]};
}
function particularsModel(y){
 const head=[[{t:'Code'},{t:'Particulars'},{t:'Make / model / serial'},{t:'Location'},{t:'Custodian'},{t:'Charge / lender'},{t:'Insured up to'},{t:'Last physically verified'},{t:'Result'}]];
 const rows=[];
 for(const a of state.assets){if(!bookRow(a,y))continue;
  const v=(a.verifications||[]).filter(v=>v.date&&dnum(v.date)<=fyE(y)).sort((p,q)=>dnum(q.date)-dnum(p.date))[0];
  rows.push({k:'',id:a.id,c:[a.code,a.desc,[a.make,a.model,a.serial].filter(Boolean).join(' / '),a.location||'',a.custodian||'',[a.charge,a.lender].filter(Boolean).join(' — '),dmy(a.insuranceUpto),v?dmy(v.date)+(v.by?' ('+v.by+')':''):'Not verified',v?(v.status||'')+(v.remarks?' — '+v.remarks:''):''] })}
 rows.sort((p,q)=>String(p.c[0]).localeCompare(String(q.c[0]),undefined,{numeric:true}));
 return{title:'Asset particulars, custody and physical verification',head,rows,cols:9,num:[]};
}

function tableHTML(m,opts={}){
 if(!m.rows.length)return`<div class="tw"><div class="empty">${opts.empty||'Nothing to show for this year.'}</div></div>`;
 const num=new Set(m.num);
 let h=`<div class="tw"><table class="t${m.kv?' kv':''}"><thead>`;
 m.head.forEach((hr,i)=>{const grp=m.head.length>1&&i===0;h+=`<tr${grp?' class="grp"':''}>`;let col=0;hr.forEach(c=>{const sp=c.span||1;h+=`<th${sp>1?` colspan="${sp}"`:''}${!grp&&num.has(col)?' class="n"':''}>${esc(c.t)}</th>`;col+=sp});h+='</tr>'});
 h+='</thead><tbody>';
 for(const r of m.rows){
  if(r.k==='g'){h+=`<tr class="g"><td colspan="${m.cols}">${esc(r.c[0])}</td></tr>`;continue}
  const click=opts.click&&r.id?` class="click" data-open="${r.id}"`:(r.k?` class="${r.k}"`:'');
  h+=`<tr${click}>`+r.c.map((v,i)=>{let cell=num.has(i)?`<td class="n">${esc(fmt(v))}</td>`:`<td>${esc(v)}</td>`;if(opts.cell)cell=opts.cell(r,i,cell)||cell;return cell}).join('')+'</tr>';
 }
 return h+'</tbody></table></div>'+(m.note?`<p class="note">${esc(m.note)}</p>`:'');
}

/* ---------- rendering ---------- */
function render(){
 if(!ui.cid){renderHome();return}
 document.querySelectorAll('.tab').forEach(t=>t.setAttribute('aria-selected',t.dataset.tab===ui.tab));
 headerStatus();renderFY();
 const m=$('#main');
 if(ui.tab==='client')m.innerHTML=viewClient();
 else if(ui.tab==='assets')m.innerHTML=ui.draft?viewForm():viewAssets();
 else if(ui.tab==='book')m.innerHTML=viewBook();
 else if(ui.tab==='it')m.innerHTML=viewIT();
 else if(ui.tab==='report')m.innerHTML=viewReport();
 else if(ui.tab==='dt')m.innerHTML=viewDT();
 else m.innerHTML=viewAR();
 if(ui.tab==='assets'&&ui.draft)updateCalc();
 afterRender();
}
function renderFY(){
 const l=fyList();if(!l.includes(ui.fy))ui.fy=Math.min(Math.max(curFY()-1,state.client.startFY),l[l.length-1]);
 $('#fySel').innerHTML=l.map(y=>`<option value="${y}"${y===ui.fy?' selected':''}>${fyL(y)}</option>`).join('');
}
function sampleBanner(){return state.sample?`<div class="banner no-print">This is example data so you can see how the register works.</div>`:''}

function opt(list,val,blank){return(blank?`<option value="">${blank}</option>`:'')+list.map(o=>{const[v,l]=Array.isArray(o)?o:[o,o];return`<option value="${esc(v)}"${String(val??'')===String(v)?' selected':''}>${esc(l)}</option>`}).join('')}

function viewClient(){
 const c=state.client,fyOpts=[];for(let y=2010;y<=curFY()+25;y++)fyOpts.push([y,fyL(y)]);
 const f=(k,l,inp,w)=>`<label class="fld${w?' w2':''}"><span>${l}</span>${inp}</label>`;
 const ti=(k,l,w)=>f(k,l,`<input type="text" id="c_${k}" data-c="${k}" value="${esc(c[k])}">`,w);
 const blocks=state.blocks.map(b=>{const used=state.assets.some(a=>a.itBlock===b.id);return`<tr>
  <td><input type="text" id="b_${b.id}_name" data-b="${b.id}:name" value="${esc(b.name)}"></td>
  <td style="width:110px"><input type="number" step="0.01" id="b_${b.id}_rate" data-b="${b.id}:rate" value="${esc(b.rate)}"></td>
  <td style="width:180px"><input type="number" id="b_${b.id}_op" data-op="${b.id}" value="${esc(c.itOpening[b.id]??'')}" placeholder="0"></td>
  <td style="width:90px">${used?'<span class="muted" style="font-size:12px">in use</span>':`<button class="btn danger" data-delblock="${b.id}">Remove</button>`}</td></tr>`}).join('');
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h"><h2>Client details</h2><span class="sub">Saved inside the client file along with the asset register</span></div>
 <div class="panel"><div class="grid">
  ${ti('name','Name of the assessee / entity',1)}${ti('pan','PAN')}${ti('gstin','GSTIN')}
  ${f('status','Status',`<select id="c_status" data-c="status">${opt(STATUSES,c.status)}</select>`)}
  ${ti('address','Address',1)}
  ${f('startFY','Register starts from FY',`<select id="c_startFY" data-c="startFY">${opt(fyOpts,c.startFY)}</select>`)}
  ${f('defaultBookMethod','Default book method for new assets',`<select id="c_dbm" data-c="defaultBookMethod">${opt([['SLM','SLM'],['WDV','WDV']],c.defaultBookMethod)}</select>`)}
  ${f('addlRate','Additional depreciation rate %',`<input type="number" id="c_addlRate" data-c="addlRate" value="${esc(c.addlRate)}">`)}
  ${ti('preparedBy','Prepared by (shown on report)',1)}
  <label class="fld chk w2"><input type="checkbox" id="c_newRegime" data-c="newRegime"${c.newRegime?' checked':''}><span>Opted for s.115BAA / 115BAB / 115BAC — additional depreciation not allowed</span></label>
 </div></div>
 <div class="sec-h"><h2>Income-tax blocks of assets</h2><span class="sub">Opening WDV is as on 01.04.${c.startFY} (start of the register)</span></div>
 <div class="tw"><table class="t"><thead><tr><th>Block</th><th class="n">Rate %</th><th class="n">Opening WDV 01.04.${c.startFY}</th><th></th></tr></thead><tbody>${blocks}</tbody></table></div>
 <div><button class="btn" id="bAddBlock">Add block</button></div>
 <p class="note">Assets put to use before the register start year are treated as already included in the opening WDV of their block, so they are not added again. Their sale value is still deducted from the block when disposed. Enter accumulated book depreciation for such assets in each asset's book section.</p>
 </div>`;
}

function viewAssets(){
 const y=ui.fy,q=ui.q.toLowerCase();
 let list=state.assets.filter(a=>{
  if(ui.cls&&a.assetClass!==ui.cls)return false;
  const disp=a.dispDate&&dnum(a.dispDate)<=fyE(y);
  if(ui.st==='noinv'&&invoiceCount(a.id))return false;
  if(ui.st==='active'&&disp)return false; if(ui.st==='disposed'&&!disp)return false;
  if(q&&!JSON.stringify([a.code,a.desc,a.make,a.model,a.serial,a.supplier,a.location,a.custodian]).toLowerCase().includes(q))return false;
  return true});
 list.sort((p,q2)=>String(p.code).localeCompare(String(q2.code),undefined,{numeric:true}));
 const bname=id=>(state.blocks.find(b=>b.id===id)||{}).name||'—';
 const rows=list.map(a=>{const r=bookRow(a,y);const disp=a.dispDate&&dnum(a.dispDate)<=fyE(y);const future=acqD(a)&&dnum(acqD(a))>fyE(y),idle=!future&&notUsedBy(a,fyE(y))&&!disp;
  return`<tr class="click" data-open="${a.id}"><td>${esc(a.code)}</td><td>${esc(a.desc)}</td><td>${esc(a.assetClass)}</td><td>${dmy(useDate(a))}</td><td class="n">${fmt(bookCost(a))}</td><td class="n">${r?fmt(r.nbvClose):'–'}</td><td>${a.itIneligible?'<span class="pill off">Not eligible</span>':esc(bname(a.itBlock))}</td><td>${esc(a.location||'')}</td><td>${invoiceCell(a.id)}</td><td>${disp?`<span class="pill off">Disposed ${dmy(a.dispDate)}</span>`:future?'<span class="pill half">Later year</span>':idle?'<span class="pill half">Not put to use</span>':'<span class="pill on">In use</span>'}</td></tr>`}).join('');
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h"><h2>Asset register</h2><span class="sub">Click a row to view or edit. Net block shown as at 31.03.${y+1}.</span><div class="right"><button class="btn" id="bCSV">Export register (CSV)</button><button class="btn pri" id="bAdd">Add asset</button></div></div>
 <div class="filters"><input type="text" id="q" placeholder="Search code, description, serial, supplier…" value="${esc(ui.q)}">
 <select id="fcls">${opt(CLASSES,ui.cls,'All classes')}</select>
 <select id="fst">${opt([['all','All assets'],['active','In use at year end'],['disposed','Disposed by year end'],['noinv','Purchase invoice not attached']],ui.st)}</select></div>
 ${list.length?`<div class="tw"><table class="t"><thead><tr><th>Code</th><th>Description</th><th>Class</th><th>Put to use</th><th class="n">Cost</th><th class="n">Net block 31.03.${y+1}</th><th>IT block</th><th>Location</th><th>Invoice</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table></div>`
 :`<div class="tw"><div class="empty">${state.assets.length?'No assets match the filters.':'No assets yet. Use “Add asset” to enter the first one.'}</div></div>`}
 </div>`;
}

function fieldHTML([k,l,t,o],d){
 o=o||{};const id='f_'+k,val=d[k];
 let inp;
 if(t==='c')return`<label class="fld chk${o.w?' w2':''}"><input type="checkbox" id="${id}" data-f="${k}"${val?' checked':''}><span>${esc(l)}</span></label>`;
 if(t==='s'){let list=o.o;
  if(list==='CLASSES')list=CLASSES;else if(list==='MODES')list=MODES;else if(list==='INELIG')list=INELIG;else if(list==='BLOCKS')list=state.blocks.map(b=>[b.id,b.name+' — '+b.rate+'%']);else if(list==='SCH2')list=SCH2.map(([nm,lf])=>[nm,nm+' — '+lf+' yrs']);
  const blank=o.o==='BLOCKS'?'Not depreciable (e.g. land)':(o.o==='MODES'||o.o==='SCH2'||o.o==='INELIG')?'—':null;
  inp=`<select id="${id}" data-f="${k}">${opt(list,val,blank)}</select>`}
 else if(t==='ta')inp=`<textarea id="${id}" data-f="${k}" rows="2">${esc(val)}</textarea>`;
 else{const ty=t==='d'?'date':(t==='a'||t==='n')?'number':'text';inp=`<input type="${ty}"${t==='a'||t==='n'?' step="any"':''} id="${id}" data-f="${k}" value="${esc(val)}">`}
 return`<label class="fld${o.w?' w2':''}"><span>${esc(l)}</span>${inp}</label>`;
}
function viewForm(){
 const d=ui.draft,isNew=!state.assets.some(a=>a.id===d.id);
 const secs=FORM.map(s=>`<fieldset><legend>${s.t}</legend><div class="grid">${s.f.map(f=>fieldHTML(f,d)).join('')}</div></fieldset>`).join('');
 const ver=(d.verifications||[]).map((v,i)=>`<tr><td><input type="date" id="v_${i}_date" data-v="${i}:date" value="${esc(v.date)}"></td><td><input type="text" id="v_${i}_by" data-v="${i}:by" value="${esc(v.by)}"></td><td><select id="v_${i}_st" data-v="${i}:status">${opt(['Found','Found — damaged','Not found','Not in use','Transferred'],v.status)}</select></td><td><input type="text" id="v_${i}_rm" data-v="${i}:remarks" value="${esc(v.remarks)}"></td><td><button class="btn danger" data-delv="${i}">Remove</button></td></tr>`).join('');
 return`<div class="sec-h"><h2>${isNew?'New asset':esc(d.code||'Asset')+' — '+esc(d.desc||'')}</h2><span class="sub">Figures in ₹. Book and IT depreciation update as you type.</span></div>
 <div class="formwrap"><div>${secs}
 ${attachmentsHTML(d)}
 <fieldset><legend>Physical verification log</legend>
  <div class="tw"><table class="t"><thead><tr><th>Date</th><th>Verified by</th><th>Result</th><th>Remarks</th><th></th></tr></thead><tbody>${ver||'<tr><td colspan="5" class="muted">No verification recorded.</td></tr>'}</tbody></table></div>
  <div style="margin-top:8px"><button class="btn" id="bAddV">Add verification</button></div></fieldset>
 <div class="actions"><button class="btn pri" id="bSaveAsset">Save asset</button><button class="btn" id="bCancel">Cancel</button>${isNew?'':'<button class="btn" id="bARAsset">Asset report</button><button class="btn" id="bDup">Duplicate</button><button class="btn danger" id="bDel">Delete asset</button>'}</div>
 </div><aside class="panel calc" id="calc"></aside></div>`;
}
function withDraft(d,fn){const saved=state.assets;state.assets=saved.filter(a=>a.id!==d.id).concat([d]);try{return fn()}finally{state.assets=saved}}
function updateCalc(){
 const d=ui.draft,el=$('#calc');if(!el)return;const y=ui.fy;
 withDraft(d,()=>{
 const r=bookRow(d,y);const ia=d.itIneligible?null:itAssetYear(d,y);
 const blk=state.blocks.find(b=>b.id===d.itBlock);
 const hist=[];for(let k=state.client.startFY;k<=y;k++){const br=bookRow(d,k),ir=d.itIneligible?null:itAssetYear(d,k);if(br||ir)hist.push({k,br,ir})}
 el.innerHTML=`<h3>Working — FY ${fyL(y)}</h3><dl>
 <dt>Cost as per books</dt><dd>${fmt(bookCost(d))}</dd>
 <dt>Actual cost for IT</dt><dd>${d.itIneligible?'Not eligible':d.itBlock?fmt(taxCost(d)):'—'}</dd>
 <dt>Book rate</dt><dd>${esc(rateLabel(d))}</dd>
 ${r?`<dt>Net block 01.04.${y}</dt><dd>${fmt(r.nbvOpen)}</dd><dt>Depreciation (${r.days} days)</dt><dd>${fmt(r.dep)}</dd><dt>Net block 31.03.${y+1}</dt><dd>${fmt(r.nbvClose)}</dd>${r.disp?`<dt>Profit / (loss) on disposal</dt><dd>${fmt(r.pl)}</dd>`:''}`:`<dt class="muted" style="grid-column:1/-1">Not held during FY ${fyL(y)}</dt>`}
 ${d.itIneligible?'':blk?`<dt>IT block rate</dt><dd>${blk.rate}%</dd>`:''}
 ${ia?`<dt>IT WDV 01.04.${y}</dt><dd>${fmt(ia.opening)}</dd>${ia.days!==null?`<dt>IT — days used, rate</dt><dd>${ia.days}, ${ia.half?'half':'full'}</dd>`:''}<dt>IT depreciation</dt><dd>${fmt(ia.dep)}</dd>${ia.addl?`<dt>of which additional</dt><dd>${fmt(ia.addl)}</dd>`:''}<dt>IT WDV 31.03.${y+1}</dt><dd>${fmt(ia.closing)}</dd>`:''}
 </dl>
 ${hist.length?`<h3 style="margin-top:14px">Year-wise</h3><div style="overflow-x:auto"><table class="t" style="font-size:11.5px"><thead><tr><th>FY</th><th class="n">Book dep.</th><th class="n">Net block</th><th class="n">IT dep.</th><th class="n">IT WDV</th></tr></thead><tbody>${hist.map(h=>`<tr><td>${fyL(h.k)}</td><td class="n">${h.br?fmt(h.br.dep):''}</td><td class="n">${h.br?fmt(h.br.nbvClose):''}</td><td class="n">${d.itIneligible?'NA':h.ir?fmt(h.ir.dep):''}</td><td class="n">${d.itIneligible?'NA':h.ir?fmt(h.ir.closing):''}</td></tr>`).join('')}</tbody></table></div>`:''}
 ${r&&r.notUsed?`<p class="note warn">${esc(nuNote(d,y))}.</p>`:''}${d.itIneligible?`<p class="note warn">Excluded from all Income-tax blocks${d.itIneligibleReason?': '+esc(d.itIneligibleReason):''}.</p>`:''}${d.gstItc&&n(d.gst)?'<p class="note">GST excluded from cost since ITC is claimed (s.16(3) CGST Act).</p>':''}${d.addl&&state.client.newRegime?'<p class="note warn">Client has opted for a concessional regime; additional depreciation is not computed.</p>':''}${d.bookMethod==='WDV'&&d.bookBasis!=='rate'&&!n(d.residualPct)?'<p class="note warn">WDV with nil residual value gives an unusable rate. Enter a residual %.</p>':''}`;
 });
}

function viewBook(){
 const y=ui.fy;
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h"><h2>Depreciation as per books — FY ${fyL(y)}</h2><span class="sub">Pro-rata by days from date put to use; up to date of disposal</span></div>
 <div class="rep-sec"><h3>${summaryModel(y).title}</h3>${tableHTML(summaryModel(y))}</div>
 <div class="rep-sec"><h3>Asset-wise schedule</h3>${tableHTML(bookModel(y),{click:true})}</div>
 <div class="rep-sec"><h3>${disposalModel(y).title}</h3>${tableHTML(disposalModel(y),{click:true,empty:'No disposals during this year.'})}</div>
 </div>`;
}
function itBlockHTML(y){
 const m=itModel(y);
 const cell=(r,i,c)=>{if(i===0&&r.bid&&!r.k){return`<td>${esc(r.c[0])}<div style="margin-top:3px"><label style="font-size:11.5px;display:inline-flex;gap:5px;align-items:center" class="${r.held===0&&!r.ceased?'warn':'muted'}"><input type="checkbox" data-ceased="${y}:${r.bid}"${r.ceased?' checked':''}> Block ceases this year${r.held===0&&!r.ceased?' (no asset of this block left in register)':''}</label></div></td>`}};
 return`<div class="rep-sec"><h3>${m.title}</h3>${tableHTML(m,{cell,empty:'No blocks with balances for this year. Enter opening WDV on the Client tab or add assets.'})}</div>
 <div class="rep-sec"><h3>${itAssetModel(y).title}</h3>${tableHTML(itAssetModel(y),{click:true,empty:'No eligible assets in any block for this year.'})}</div>
 <div class="rep-sec"><h3>${itAddsModel(y).title}</h3>${tableHTML(itAddsModel(y),{click:true,empty:'No additions during this year.'})}</div>
 ${itYear(y).inelig.length?`<div class="rep-sec"><h3>${itInelModel(y).title}</h3>${tableHTML(itInelModel(y),{click:true})}</div>`:''}`;
}
function viewIT(){
 const y=ui.fy,years=ui.allYears?fyList():[y];
 const chartSvg=itChart();
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h"><h2>Depreciation as per Income-tax Act</h2><span class="sub">Block-wise WDV, s.32 read with s.43(6); half rate where used for less than 180 days</span>
 <div class="right"><label class="chkrow"><label><input type="checkbox" id="allYears"${ui.allYears?' checked':''}> Show every year</label></label></div></div>
 ${chartSvg}
 ${years.map(k=>`<div class="stack" style="gap:12px"><h2 style="font-size:17px">FY ${fyL(k)} <span class="muted" style="font-weight:500">· AY ${fyL(k+1)}</span></h2>${itBlockHTML(k)}</div>`).join('<hr style="border:0;border-top:1px solid var(--line);width:100%">')}
 <p class="note">Sale value of an asset reduces the block in the year of transfer. If it exceeds the block balance, the excess is short-term capital gain u/s 50. If all assets of a block are transferred, tick "Block ceases" to treat the balance as short-term capital loss. Additional depreciation is computed at the rate set on the Client tab (half in the first year if used less than 180 days, balance in the next year).</p>
 </div>`;
}
function itChart(){
 const ys=fyList();if(!ys.length)return'';
 const data=ys.map(y=>{const d=itYear(y);return{y,dep:d.rows.reduce((s,r)=>s+r.dep,0),close:d.rows.reduce((s,r)=>s+r.closing,0)}});
 const max=Math.max(1,...data.map(d=>Math.max(d.dep,d.close)));
 const W=Math.max(420,ys.length*110+80),H=210,pl=70,pb=34,pt=14,ch=H-pb-pt,bw=30;
 const step=(W-pl-20)/ys.length,sc=v=>ch*v/max;
 const nice=v=>v>=1e7?(v/1e7).toFixed(2)+' Cr':v>=1e5?(v/1e5).toFixed(2)+' L':Math.round(v).toLocaleString('en-IN');
 let g='';for(let i=0;i<=4;i++){const v=max*i/4,yy=pt+ch-sc(v);g+=`<line x1="${pl}" x2="${W-10}" y1="${yy}" y2="${yy}" stroke="var(--line)"/><text x="${pl-6}" y="${yy+4}" text-anchor="end" font-size="10.5" fill="var(--muted)">${nice(v)}</text>`}
 data.forEach((d,i)=>{const x=pl+step*i+step/2;
  g+=`<rect x="${x-bw-2}" y="${pt+ch-sc(d.close)}" width="${bw}" height="${sc(d.close)}" fill="var(--line)"><title>Closing WDV ${fmt(d.close)}</title></rect>`;
  g+=`<rect x="${x+2}" y="${pt+ch-sc(d.dep)}" width="${bw}" height="${sc(d.dep)}" fill="var(--accent)"><title>Depreciation ${fmt(d.dep)}</title></rect>`;
  g+=`<text x="${x}" y="${H-12}" text-anchor="middle" font-size="11" fill="var(--ink)">${fyL(d.y)}</text>`});
 return`<div class="panel"><div class="sec-h" style="margin-bottom:4px"><h3 style="font-size:15px">Year-wise depreciation and closing WDV (IT)</h3><span class="sub"><span style="display:inline-block;width:10px;height:10px;background:var(--accent);border-radius:2px"></span> Depreciation &nbsp; <span style="display:inline-block;width:10px;height:10px;background:var(--line);border-radius:2px"></span> Closing WDV</span></div>
 <div style="overflow-x:auto"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Income tax depreciation by year">${g}</svg></div></div>`;
}

const REP=[['summary','Summary by asset class (books)',summaryModel],['register','Asset-wise schedule (books)',bookModel],['disposals','Disposals during the year',disposalModel],['it','Income-tax depreciation chart (block-wise)',itModel],['itAsset','Income-tax depreciation & WDV (asset-wise)',itAssetModel],['itInel','Assets not eligible for IT depreciation',itInelModel],['itAdds','Additions — Income-tax particulars',itAddsModel],['particulars','Asset particulars & physical verification',particularsModel],['dt','Deferred tax computation',dtModels],['invoices','Purchase invoice index',y=>invoiceModel(y)]];
function viewReport(){
 const y=ui.fy,c=state.client;
 const body=REP.filter(([k])=>ui.rep[k]).flatMap(([k,l,fn])=>[].concat(fn(y))).map(m=>`<div class="rep-sec"><h3>${esc(m.title)}</h3>${tableHTML(m,{empty:'Nil'})}</div>`).join('');
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h no-print"><h2>Yearly report — FY ${fyL(y)}</h2><div class="right"><button class="btn" id="bPrint">Print</button><button class="btn pri" id="bPDF">Download PDF</button></div></div>
 <div class="panel no-print"><div class="chkrow">${REP.map(([k,l])=>`<label><input type="checkbox" data-rep="${k}"${ui.rep[k]?' checked':''}> ${l}</label>`).join('')}</div></div>
 <div class="rep-h"><h2>${esc(c.name||'Unnamed client')}</h2><div class="muted">${[c.pan&&'PAN '+c.pan,c.gstin&&'GSTIN '+c.gstin,c.status,c.address].filter(Boolean).map(esc).join(' · ')}</div>
 <div><strong>Fixed Asset Register — FY ${fyL(y)} (AY ${fyL(y+1)})</strong></div></div>
 ${body||'<p class="muted">Select at least one section.</p>'}
 ${c.preparedBy?`<p class="note">Prepared by: ${esc(c.preparedBy)}</p>`:''}
 </div>`;
}

/* ---------- PDF ---------- */
function makePDF(title,models,fname){
 const c=state.client;
 if(!window.jspdf||!window.jspdf.jsPDF){toast('PDF engine did not load. Use Print and choose “Save as PDF”.');return}
 const {jsPDF}=window.jspdf;const doc=new jsPDF({orientation:'landscape',unit:'pt',format:'a4'});
 if(typeof doc.autoTable!=='function'){toast('PDF table plugin did not load. Use Print instead.');return}
 const W=doc.internal.pageSize.getWidth(),H=doc.internal.pageSize.getHeight(),M=28,ink=[26,37,34],acc=[30,107,92];
 const clean=s=>String(s).replace(/[—–]/g,'-').replace(/₹/g,'Rs.');
 doc.setFont('helvetica','bold');doc.setFontSize(15);doc.setTextColor(...ink);doc.text(clean(c.name||'Unnamed client'),M,40);
 doc.setFont('helvetica','normal');doc.setFontSize(9.5);
 const sub=[c.pan&&'PAN '+c.pan,c.gstin&&'GSTIN '+c.gstin,c.status].filter(Boolean).join('   |   ');
 doc.text(clean(sub),M,55);if(c.address)doc.text(clean(c.address),M,68);
 doc.setFont('helvetica','bold');doc.setFontSize(11.5);doc.text(clean(title),M,c.address?86:72);
 doc.setDrawColor(...ink);doc.setLineWidth(1);doc.line(M,(c.address?92:78),W-M,(c.address?92:78));
 let yPos=c.address?104:90;
 for(const m of models){
  const num=new Set(m.num);
  if(m.pageBreak&&yPos>110){doc.addPage();yPos=40}
  if(yPos>H-90){doc.addPage();yPos=40}
  doc.setFont('helvetica','bold');doc.setFontSize(m.small?9.5:10.5);doc.setTextColor(...acc);doc.text(clean(m.title),M,yPos);doc.setTextColor(...ink);
  const head=m.head.map((hr,i)=>{let col=0;return hr.map(h=>{const o={content:clean(h.t),colSpan:h.span||1,styles:{halign:(m.head.length>1&&i===0)?'center':(num.has(col)?'right':'left')}};col+=h.span||1;return o})});
  const body=m.rows.length?m.rows.map(r=>{
   if(r.k==='g')return[{content:clean(r.c[0]),colSpan:m.cols,styles:{fontStyle:'bold',textColor:acc,fillColor:[240,245,243]}}];
   return r.c.map((v,i)=>({content:num.has(i)?fmt(v,true):clean(v??''),styles:Object.assign({halign:num.has(i)?'right':'left'},r.k==='s'?{fontStyle:'bold'}:{},r.k==='t'?{fontStyle:'bold',fillColor:[229,236,233]}:{})}));
  }):[[{content:'Nil',colSpan:m.cols,styles:{textColor:[110,110,110]}}]];
  const cs=m.kv?{0:{fontStyle:'bold',cellWidth:150,textColor:[80,92,88]},2:{fontStyle:'bold',cellWidth:150,textColor:[80,92,88]}}:(m.pdfCols||{});
  doc.autoTable({head:head.length?head:undefined,showHead:head.length?'everyPage':'never',body,startY:yPos+6,margin:{left:M,right:M,top:40,bottom:34},theme:'grid',
   styles:{font:'helvetica',fontSize:m.cols>12?6.6:7.4,cellPadding:3,lineColor:[205,214,210],lineWidth:.4,textColor:ink,overflow:'linebreak'},
   headStyles:{fillColor:[229,236,233],textColor:[60,72,68],fontStyle:'bold',fontSize:m.cols>12?6.4:7},columnStyles:cs});
  yPos=doc.lastAutoTable.finalY+(m.note?12:22);
  if(m.note){doc.setFont('helvetica','normal');doc.setFontSize(7.5);doc.setTextColor(90,100,96);const ln=doc.splitTextToSize(clean(m.note),W-2*M);doc.text(ln,M,yPos);doc.setTextColor(...ink);yPos+=ln.length*9+14}
 }
 const pages=doc.internal.getNumberOfPages();
 for(let i=1;i<=pages;i++){doc.setPage(i);doc.setFont('helvetica','normal');doc.setFontSize(7.5);doc.setTextColor(110,120,116);
  doc.text(clean((c.name||'')+'  |  '+title),M,H-16);
  doc.text('Page '+i+' of '+pages+(c.preparedBy?'   |   Prepared by: '+clean(c.preparedBy):''),W-M,H-16,{align:'right'});}
 doc.save(fname);
 toast('PDF downloaded');
}
function downloadPDF(){
 const y=ui.fy,cols={register:{1:{cellWidth:110},3:{cellWidth:62}},it:{0:{cellWidth:130}},itAsset:{1:{cellWidth:170}}};
 const models=REP.filter(([k])=>ui.rep[k]).flatMap(([k,,fn])=>[].concat(fn(y)).map(m=>Object.assign(m,{pdfCols:m.pdfCols||cols[k]})));
 makePDF('Fixed Asset Register — FY '+fyL(y)+' (AY '+fyL(y+1)+')',models,slug(state.client.name)+'_FAR_FY'+fyL(y)+'.pdf');
}

/* ---------- deferred tax ---------- */
const DT_PRESETS=[['','Custom — enter rates'],['22|10|4','Domestic company u/s 115BAA — 22% + 10% SC + 4% cess (25.168%)'],['15|10|4','Domestic company u/s 115BAB — 15% + 10% SC + 4% cess (17.16%)'],['25|0|4','Domestic company — 25% + 4% cess (26%)'],['25|7|4','Domestic company — 25% + 7% SC + 4% cess (27.82%)'],['30|0|4','Company / Firm / LLP — 30% + 4% cess (31.2%)'],['30|7|4','Company — 30% + 7% SC + 4% cess (33.384%)'],['30|12|4','Company / Firm / LLP — 30% + 12% SC + 4% cess (34.944%)']];
const DT_SUGGEST=['Disallowance u/s 43B — statutory dues / bonus unpaid','Disallowance u/s 43B(h) — MSME dues unpaid beyond time','Provision for gratuity','Provision for leave encashment','Disallowance u/s 40(a)(i)/(ia) — TDS not deducted / paid','Provision for doubtful debts','Unabsorbed depreciation','Brought forward business loss','Preliminary expenses — balance allowable u/s 35D','Expenses claimed in tax ahead of books','Income in books taxable in later years'];
const effRate=r=>r?n(r.base)*(1+n(r.sc)/100)*(1+n(r.cess)/100):0;
function dtGet(y){return state.dt[y]||null}
function dtEnsure(y){if(!state.dt[y]){const p=state.dt[y-1];state.dt[y]={base:p?p.base:25,sc:p?p.sc:0,cess:p?p.cess:4,items:p?(p.items||[]).map(i=>({desc:i.desc,type:i.type,open:i.close,close:'',rec:i.rec})):[]}}return state.dt[y]}
function dtDep(y){
 const d=itYear(y),out=[];let excl=0,exclOpen=0,idle=0,idleO=0;
 for(const r of d.rows){
  let bo=0,bc=0;
  for(const a of state.assets){if(a.itBlock!==r.b.id||a.itIneligible)continue;const br=bookRow(a,y);if(br){if(br.notUsedOpen&&!br.addG)idleO+=br.nbvOpen;else bo+=br.nbvOpen;if(br.notUsed)idle+=br.nbvClose;else bc+=br.nbvClose}}
  if(!(bo||bc||r.opening||r.closing))continue;
  out.push({b:r.b,bo,bc,io:r.opening,ic:r.closing,dO:bo-r.opening,dC:bc-r.closing});
 }
 for(const a of state.assets){if(a.itBlock&&!a.itIneligible)continue;if(a.bookMethod==='NONE')continue;const br=bookRow(a,y);if(br){excl+=br.nbvClose;exclOpen+=br.nbvOpen}}
 const t=k=>out.reduce((s,x)=>s+x[k],0);
 return{rows:out,bo:t('bo'),bc:t('bc'),io:t('io'),ic:t('ic'),dO:t('dO'),dC:t('dC'),excl,exclOpen,idle,idleO};
}
function dtCalc(y){
 const r=dtGet(y);if(!r)return null;
 const prev=dtGet(y-1),cr=effRate(r)/100,or=(has(r.openEff)?n(r.openEff):(prev?effRate(prev):effRate(r)))/100;
 const dep=dtDep(y),lines=[];
 lines.push({desc:'Depreciation — difference between WDV as per books and as per Income-tax Act',auto:true,type:'',so:dep.dO,sc:dep.dC,rec:true});
 (r.items||[]).forEach(i=>{const sg=i.type==='DTL'?1:-1;lines.push({desc:i.desc||'(no description)',type:i.type,so:sg*n(i.open),sc:sg*n(i.close),rec:i.rec!==false})});
 let oN=0,cN=0,rateEff=0;
 lines.forEach(l=>{l.dO=l.rec?r0(l.so*or):0;l.dC=l.rec?r0(l.sc*cr):0;l.chg=l.dC-l.dO;if(l.rec){oN+=l.dO;cN+=l.dC;rateEff+=l.so*(cr-or)}});
 const booksOpen=has(r.booksOpen)?n(r.booksOpen):null,openUsed=booksOpen!==null?booksOpen:oN;
 let prevClose=null;if(prev&&y-1>=state.client.startFY){const pc=dtCalc(y-1);if(pc)prevClose=pc.cN}
 return{r,cr,or,dep,lines,oN,cN,openUsed,booksOpen,prevClose,chg:cN-openUsed,rateEff:r0(rateEff),diffOpen:booksOpen!==null?booksOpen-oN:0};
}
const dtSide=v=>v>0?'DTL':v<0?'DTA':'—';
const pct=v=>(Math.round(v*100000)/1000).toFixed(3).replace(/\.?0+$/,'')+'%';
function dtDepModel(y){
 const d=dtDep(y);
 const head=[[{t:'',span:1},{t:'WDV as per books',span:2},{t:'WDV as per Income-tax Act',span:2},{t:'Timing difference',span:2}],
  [{t:'Block of assets'},{t:'01.04.'+y,n:1},{t:'31.03.'+(y+1),n:1},{t:'01.04.'+y,n:1},{t:'31.03.'+(y+1),n:1},{t:'01.04.'+y,n:1},{t:'31.03.'+(y+1),n:1}]];
 const rows=d.rows.map(x=>({k:'',c:[x.b.name+' ('+x.b.rate+'%)',x.bo,x.bc,x.io,x.ic,x.dO,x.dC]}));
 if(rows.length)rows.push({k:'t',c:['Total',d.bo,d.bc,d.io,d.ic,d.dO,d.dC]});
 const note='Positive difference (book WDV higher) gives a deferred tax liability; negative gives a deferred tax asset. Book WDV covers only assets in an IT block.'+(d.excl?' Excluded: book WDV of '+fmt(d.excl)+' in assets not eligible for IT depreciation or without an IT block (permanent difference).':'')+(d.idle?' Also excluded: '+fmt(d.idle)+' of assets acquired but not put to use by 31.03.'+(y+1)+' (no difference in tax base).':'');
 return{title:'Timing difference on depreciation — FY '+fyL(y),head,rows,cols:7,num:[1,2,3,4,5,6],note};
}
function dtCompModel(y){
 const c=dtCalc(y);if(!c)return null;
 const head=[[{t:'',span:2},{t:'Timing difference',span:2},{t:'Deferred tax',span:3}],
  [{t:'Particulars'},{t:'Nature'},{t:'01.04.'+y,n:1},{t:'31.03.'+(y+1),n:1},{t:'Opening @ '+pct(c.or),n:1},{t:'Closing @ '+pct(c.cr),n:1},{t:'Charge / (credit) to P&L',n:1}]];
 const rows=c.lines.map(l=>({k:'',c:[l.desc+(l.rec?'':' (not recognised)'),l.auto?dtSide(l.sc||l.so):l.type,Math.abs(l.so),Math.abs(l.sc),l.dO,l.dC,l.chg]}));
 rows.push({k:'t',c:['Net deferred tax liability / (asset)','',' ',' ',c.oN,c.cN,c.cN-c.oN]});
 return{title:'Deferred tax computation — FY '+fyL(y)+' (DTL positive, DTA in brackets)',head,rows,cols:7,num:[2,3,4,5,6],pdfCols:{0:{cellWidth:230}}};
}
function dtSumModel(y){
 const c=dtCalc(y);if(!c)return null;
 const acct=c.cN>=0?'Deferred tax liability (net)':'Deferred tax asset (net)';
 const P=[['Effective tax rate at 31.03.'+(y+1),pct(c.cr)+' ('+n(c.r.base)+'% + '+n(c.r.sc)+'% SC + '+n(c.r.cess)+'% cess)'],['Rate applied to opening balance',pct(c.or)],
  ['Opening balance'+(c.booksOpen!==null?' (as per books)':' (computed)'),fmt(Math.abs(c.openUsed),true)+' '+dtSide(c.openUsed)],['Closing balance at 31.03.'+(y+1),fmt(Math.abs(c.cN),true)+' '+dtSide(c.cN)],
  ['Deferred tax '+(c.chg>=0?'charge':'credit')+' to P&L for the year',fmt(Math.abs(c.chg),true)],['of which due to change in tax rate',fmt(c.rateEff,true)],
  ['Balance sheet presentation',acct+' — '+fmt(Math.abs(c.cN),true)],['Journal entry',c.chg>=0?'Deferred tax expense (P&L) Dr '+fmt(c.chg,true)+'  To '+acct:acct+' Dr '+fmt(-c.chg,true)+'  To Deferred tax (credit to P&L)']];
 const warn=[];if(c.booksOpen!==null&&Math.abs(c.diffOpen)>=1)warn.push('Books opening differs from computed opening by '+fmt(c.diffOpen,true));
 if(c.booksOpen===null&&c.prevClose!==null&&Math.abs(c.prevClose-c.oN)>=1)warn.push('Computed opening differs from FY '+fyL(y-1)+' closing ('+fmt(c.prevClose,true)+') by '+fmt(c.oN-c.prevClose,true)+'; check opening differences of other items');
 if(warn.length)P.push(['Check',warn.join('. ')],['','']);
 const rows=[];for(let i=0;i<P.length;i+=2)rows.push({k:'',c:[P[i][0],P[i][1],P[i+1]?P[i+1][0]:'',P[i+1]?P[i+1][1]:'']});
 return{title:'Deferred tax — summary and entry for FY '+fyL(y),head:[],rows,cols:4,num:[],kv:true};
}
function dtModels(y){const a=[dtDepModel(y)],b=dtCompModel(y);if(b)a.push(b,dtSumModel(y));return a}
function dtOutHTML(y){return dtModels(y).map(m=>`<div class="rep-sec"><h3>${esc(m.title)}</h3>${tableHTML(m,{empty:'No fixed assets in IT blocks for this year.'})}</div>`).join('')}
function viewDT(){
 const y=ui.fy,r=dtGet(y),prev=dtGet(y-1);
 if(!r)return`<div class="stack">${sampleBanner()}
  <div class="sec-h"><h2>Deferred tax — FY ${fyL(y)}</h2><span class="sub">AS 22 / Ind AS 12</span></div>
  <div class="panel"><p style="margin:0 0 10px">No deferred tax working for FY ${fyL(y)} yet. The depreciation timing difference below is already worked out from the register.</p><button class="btn pri" id="bDtStart">Start deferred tax working for FY ${fyL(y)}</button>${prev?' <span class="muted" style="font-size:12.5px">Rates and other timing differences will be carried from FY '+fyL(y-1)+'.</span>':''}</div>
  ${dtOutHTML(y)}</div>`;
 const pr=DT_PRESETS.find(p=>p[0]===[n(r.base),n(r.sc),n(r.cess)].join('|'));
 const items=(r.items||[]).map((it,i)=>`<tr>
  <td><input type="text" list="dtSug" id="dti_${i}_d" data-dti="${i}:desc" value="${esc(it.desc)}"></td>
  <td style="width:96px"><select id="dti_${i}_t" data-dti="${i}:type">${opt([['DTA','DTA'],['DTL','DTL']],it.type)}</select></td>
  <td style="width:150px"><input type="number" step="any" id="dti_${i}_o" data-dti="${i}:open" value="${esc(it.open)}"></td>
  <td style="width:150px"><input type="number" step="any" id="dti_${i}_c" data-dti="${i}:close" value="${esc(it.close)}"></td>
  <td style="width:90px;text-align:center"><input type="checkbox" id="dti_${i}_r" data-dti="${i}:rec"${it.rec!==false?' checked':''}></td>
  <td style="width:86px"><button class="btn danger" data-dtdel="${i}">Remove</button></td></tr>`).join('');
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h"><h2>Deferred tax — FY ${fyL(y)}</h2><span class="sub">AS 22 / Ind AS 12 · measured at the rate enacted at the balance sheet date</span><div class="right"><button class="btn" id="bDtClear">Remove this year's working</button><button class="btn pri" id="bDtPdf">Download PDF</button></div></div>
 <div class="panel"><div class="ctl">
  <label class="fld w2"><span>Tax rate preset</span><select id="dtPreset">${opt(DT_PRESETS,pr?pr[0]:'')}</select></label>
  <label class="fld"><span>Base rate %</span><input type="number" step="any" id="dt_base" data-dt="base" value="${esc(r.base)}"></label>
  <label class="fld"><span>Surcharge %</span><input type="number" step="any" id="dt_sc" data-dt="sc" value="${esc(r.sc)}"></label>
  <label class="fld"><span>Health &amp; education cess %</span><input type="number" step="any" id="dt_cess" data-dt="cess" value="${esc(r.cess)}"></label>
  <label class="fld"><span>Effective rate</span><input type="text" id="dt_eff" value="${pct(effRate(r)/100)}" readonly></label>
  <label class="fld"><span>Rate for opening balance % (optional)</span><input type="number" step="any" id="dt_openEff" data-dt="openEff" value="${esc(r.openEff)}" placeholder="${prev?pct(effRate(prev)/100)+' (FY '+fyL(y-1)+')':'same as current'}"></label>
  <label class="fld w2"><span>Opening DT balance as per books (optional; DTL +, DTA −)</span><input type="number" step="any" id="dt_booksOpen" data-dt="booksOpen" value="${esc(r.booksOpen)}" placeholder="Leave blank to use computed opening"></label>
 </div></div>
 <div class="sec-h" style="margin-bottom:0"><h3 style="font-size:16px">Other timing differences</h3><span class="sub">Enter the cumulative timing difference (not tax) at the start and end of the year</span><div class="right">${prev?'<button class="btn" id="bDtCopy">Carry rows from FY '+fyL(y-1)+'</button>':''}<button class="btn" id="bDtAdd">Add row</button></div></div>
 <div class="tw"><table class="t"><thead><tr><th>Particulars</th><th>Nature</th><th class="n">Difference 01.04.${y}</th><th class="n">Difference 31.03.${y+1}</th><th>Recognise</th><th></th></tr></thead>
 <tbody>${items||'<tr><td colspan="6" class="muted">No other timing differences. Use “Add row”.</td></tr>'}</tbody></table></div>
 <datalist id="dtSug">${DT_SUGGEST.map(x=>`<option value="${esc(x)}">`).join('')}</datalist>
 <p class="note">DTA on unabsorbed depreciation or carried forward losses is recognised only where there is virtual certainty supported by convincing evidence of future taxable income; untick "Recognise" otherwise. Permanent differences (e.g. assets not eligible for IT depreciation, s.37 disallowances) do not create deferred tax.</p>
 <div id="dtOut" class="stack">${dtOutHTML(y)}</div>
 </div>`;
}
function dtRefresh(){const o=$('#dtOut');if(o)o.innerHTML=dtOutHTML(ui.fy);const e=$('#dt_eff');if(e)e.value=pct(effRate(dtGet(ui.fy))/100)}

/* ---------- asset & group report ---------- */
const isoD=dn=>new Date(dn*864e5).toISOString().slice(0,10);
function arAsOn(){return dnum(ui.ar.asOn)||fyE(ui.fy)}
function bookRowAsOn(a,y,dn){
 const r=bookRow(a,y);if(!r)return null;
 if(dn>=fyE(y))return r;
 const u=dnum(useDate(a));if(dnum(acqD(a))>dn&&u>dn)return null;
 if(r.disp&&dnum(a.dispDate)<=dn)return r;
 const st=Math.max(fyS(y),u),d=Math.max(0,dn-st+1),dep=r.days?r0(r.dep*d/r.days):0,closeG=r.openG+r.addG,accClose=r.accOpen+dep;
 return Object.assign({},r,{dep,days:d,delG:0,accDel:0,closeG,accClose,nbvClose:closeG-accClose,disp:false,wdvSale:0,pl:0,partial:true,notUsed:u>dn});
}
function assetHistory(a,dn){
 const yEnd=fyOf(isoD(dn)),itEnd=dn>=fyE(yEnd)?yEnd:yEnd-1,itOk=!a.itIneligible&&!!a.itBlock;
 const rows=[];let bookDep=0,itDep=0,bookWDV=0,itWDV=0,first=true;
 for(let k=state.client.startFY;k<=yEnd;k++){
  const br=bookRowAsOn(a,k,dn),ir=(itOk&&k<=itEnd)?itAssetYear(a,k):null;
  if(!br&&!ir)continue;
  if(br){if(first&&br.accOpen)bookDep+=br.accOpen;bookDep+=br.dep;bookWDV=br.nbvClose;first=false}
  if(ir){itDep+=ir.dep;itWDV=ir.closing}
  rows.push({k,br,ir});
 }
 const last=rows[rows.length-1];
 if(!last||!last.br||last.k!==yEnd)bookWDV=0;
 const disposed=a.dispDate&&dnum(a.dispDate)<=dn;
 if(disposed)itWDV=0;
 return{rows,yEnd,itEnd,itOk,bookDep,itDep,bookWDV,itWDV,disposed,held:rows.length>0};
}
function assetKVModel(a){
 const blk=state.blocks.find(b=>b.id===a.itBlock);
 const other=n(a.duties)+n(a.freight)+n(a.install)+n(a.borrowing)+n(a.otherCost)+n(a.forex);
 const P=[['Asset code',a.code],['Description',a.desc],['Asset class',a.assetClass],['Make / model',[a.make,a.model].filter(Boolean).join(' / ')],['Serial / chassis no.',a.serial],['Quantity',has(a.qty)?a.qty+' '+(a.unit||''):''],
  ['Supplier',a.supplier],['Supplier GSTIN',a.supplierGstin],['Invoice no. & date',[a.invoiceNo,dmy(a.invoiceDate)].filter(Boolean).join(' dt ')],['Date of purchase',dmy(a.acqDate)],['Date put to use',dmy(a.putToUse)],
  ['Purchase price (basic)',has(a.basic)?fmt(n(a.basic)):''],['Duties, freight, installation & other costs',other?fmt(other):''],['GST on invoice',n(a.gst)?fmt(n(a.gst))+(a.gstItc?' (ITC claimed)':' (capitalised)'):''],['Subsidy / grant reduced',n(a.subsidy)?fmt(n(a.subsidy)):''],
  ['Cost as per books',fmt(bookCost(a))],['Book depreciation method',rateLabel(a)],
  ['Income-tax block',a.itIneligible?'Not eligible'+(a.itIneligibleReason?' — '+a.itIneligibleReason:''):blk?blk.name+' — '+blk.rate+'%':'Not depreciable'],['Actual cost for Income-tax',a.itIneligible||!a.itBlock?'':fmt(taxCost(a))],['Additional depreciation',a.addl&&!a.itIneligible?'Eligible u/s 32(1)(iia)':''],
  ['Location',a.location],['Custodian',a.custodian],['Charge / lender',[a.charge,a.lender].filter(Boolean).join(' — ')],['Insurance',[a.insurer,a.insuranceUpto&&'valid up to '+dmy(a.insuranceUpto)].filter(Boolean).join(', ')],
  ['Disposal',a.dispDate?[dmy(a.dispDate),a.dispMode,a.saleProceeds!==undefined&&has(a.saleProceeds)?'for Rs '+fmt(n(a.saleProceeds)):'',a.buyer].filter(Boolean).join(', '):'']].filter(p=>has(p[1]));
 const rows=[];for(let i=0;i<P.length;i+=2)rows.push({k:'',c:[P[i][0],P[i][1],P[i+1]?P[i+1][0]:'',P[i+1]?P[i+1][1]:'']});
 return{title:'Particulars of the asset',head:[],rows,cols:4,num:[],kv:true};
}
function yearHead(withDays){return[[{t:'',span:withDays?2:1},{t:'As per books',span:5},{t:'As per Income-tax Act',span:5}],
 [{t:'Financial year'},...(withDays?[{t:'Days',n:1}]:[]),{t:'Opening WDV',n:1},{t:'Additions',n:1},{t:'Depreciation',n:1},{t:'Deletion (WDV)',n:1},{t:'Closing WDV',n:1},{t:'Opening WDV',n:1},{t:'Additions',n:1},{t:'Sale value deducted',n:1},{t:'Depreciation',n:1},{t:'Closing WDV',n:1}]]}
function fyLabel(k,br,dn){return fyL(k)+(br&&br.partial?' (to '+dmy(isoD(dn))+')':'')}
function assetYearModel(a,dn,h,title){
 h=h||assetHistory(a,dn);
 const rows=h.rows.map(({k,br,ir})=>{
  const itc=!h.itOk?['NA','NA','NA','NA','NA']:k>h.itEnd?['','','','','']:ir?[ir.opening,ir.addMore+ir.addLess,ir.del,ir.dep,ir.closing]:[0,0,0,0,0];
  return{k:'',c:[fyLabel(k,br,dn),br?br.days:'',...(br?[br.nbvOpen,br.addG,br.dep,br.wdvSale,br.nbvClose]:['','','','','']),...itc]}});
 if(rows.length){const sm=f=>h.rows.reduce((s,r)=>s+(f(r)||0),0);
  rows.push({k:'t',c:['Total','',' ',sm(r=>r.br&&r.br.addG),sm(r=>r.br&&r.br.dep),sm(r=>r.br&&r.br.wdvSale),' ',' ',h.itOk?sm(r=>r.ir&&(r.ir.addMore+r.ir.addLess)):'NA',h.itOk?sm(r=>r.ir&&r.ir.del):'NA',h.itOk?sm(r=>r.ir&&r.ir.dep):'NA',' ']})}
 const notes=[];
 if(h.itOk&&h.itEnd<h.yEnd&&h.rows.length&&h.rows[h.rows.length-1].k===h.yEnd)notes.push('Income-tax depreciation is computed for complete financial years only; FY '+fyL(h.yEnd)+' is shown up to the as-on date for books.');
 {const nr=h.rows.filter(r=>r.br&&r.br.notUsed);if(nr.length)notes.push('Acquired on '+dmy(acqD(a))+' and put to use on '+dmy(useDate(a))+'; no depreciation provided for FY '+nr.map(r=>fyL(r.k)).join(', ')+'.')}
 if(h.itOk&&h.disposed)notes.push('On sale, the difference between the asset’s IT WDV and the sale value stays in the block.');
 return{title:title||'Year-wise depreciation and WDV',head:yearHead(true),rows,cols:12,num:[1,2,3,4,5,6,7,8,9,10,11],note:notes.join(' '),small:!!title};
}
function assetSumModel(a,dn,h){
 h=h||assetHistory(a,dn);const d=dmy(isoD(dn)),itd=dmy(isoD(fyE(h.itEnd)));
 const P=[['Cost as per books',fmt(bookCost(a))],['Status as on '+d,!h.held?'Not yet acquired':h.disposed?'Disposed on '+dmy(a.dispDate):'Held'],
  ['Depreciation charged to date (books)',fmt(h.bookDep)],['WDV as per books as on '+d,fmt(h.bookWDV)],
  ['IT depreciation claimed up to '+itd,h.itOk?fmt(h.itDep):'Not eligible'],['IT WDV as on '+itd,h.itOk?fmt(h.itWDV):'Not eligible']];
 const rows=[];for(let i=0;i<P.length;i+=2)rows.push({k:'',c:[P[i][0],P[i][1],P[i+1][0],P[i+1][1]]});
 return{title:'Position as on '+d,head:[],rows,cols:4,num:[],kv:true};
}
function groupList(){
 const g=[['all','All assets']];
 CLASSES.forEach(c=>{if(state.assets.some(a=>a.assetClass===c))g.push(['cls:'+c,'Asset class — '+c])});
 state.blocks.forEach(b=>{if(state.assets.some(a=>a.itBlock===b.id&&!a.itIneligible)||n(state.client.itOpening[b.id]))g.push(['blk:'+b.id,'IT block — '+b.name+' ('+b.rate+'%)'])});
 return g;
}
function groupMembers(g){
 if(g.startsWith('cls:'))return state.assets.filter(a=>a.assetClass===g.slice(4));
 if(g.startsWith('blk:'))return state.assets.filter(a=>a.itBlock===g.slice(4)&&!a.itIneligible);
 return state.assets.slice();
}
function groupYearModel(g,dn){
 const mem=groupMembers(g),yEnd=fyOf(isoD(dn)),itEnd=dn>=fyE(yEnd)?yEnd:yEnd-1,rows=[];
 const S=Object.fromEntries(['bd','ba','bdel','id','ia','idel'].map(k=>[k,0]));
 for(let k=state.client.startFY;k<=yEnd;k++){
  const brs=mem.map(a=>bookRowAsOn(a,k,dn)).filter(Boolean);
  let it=null;
  if(k<=itEnd){
   if(g==='all'||g.startsWith('blk:')){const rs=itYear(k).rows.filter(r=>g==='all'||r.b.id===g.slice(4));it={o:0,a:0,d:0,dep:0,c:0};rs.forEach(r=>{it.o+=r.opening;it.a+=r.addMore+r.addLess;it.d+=r.del;it.dep+=r.dep;it.c+=r.closing})}
   else{it={o:0,a:0,d:0,dep:0,c:0};mem.forEach(a=>{const i=itAssetYear(a,k);if(i){it.o+=i.opening;it.a+=i.addMore+i.addLess;it.d+=i.del;it.dep+=i.dep;it.c+=i.closing}})}
  }
  const hasIT=it&&(it.o||it.a||it.d||it.dep||it.c);
  if(!brs.length&&!hasIT)continue;
  const sb=f=>brs.reduce((s,r)=>s+r[f],0),part=brs.some(r=>r.partial);
  const b=[sb('nbvOpen'),sb('addG'),sb('dep'),sb('wdvSale'),sb('nbvClose')];
  S.ba+=b[1];S.bd+=b[2];S.bdel+=b[3];
  const ic=it?[it.o,it.a,it.d,it.dep,it.c]:['','','','',''];if(it){S.ia+=it.a;S.idel+=it.d;S.id+=it.dep}
  rows.push({k:'',c:[fyL(k)+(part?' (to '+dmy(isoD(dn))+')':''),...b,...ic]});
 }
 if(rows.length)rows.push({k:'t',c:['Total',' ',S.ba,S.bd,S.bdel,' ',' ',S.ia,S.idel,S.id,' ']});
 const note=[g.startsWith('cls:')?'Income-tax figures for an asset class are the sum of the notional asset-wise WDV of its assets (assets not eligible for IT depreciation are excluded).':'Income-tax figures are the block totals, including any opening WDV not assigned to individual assets.',
  itEnd<yEnd?'Income-tax depreciation is computed for complete financial years only.':''].join(' ').trim();
 return{title:'Year-wise depreciation and WDV',head:yearHead(false),rows,cols:11,num:[1,2,3,4,5,6,7,8,9,10],note};
}
function groupAssetsModel(g,dn){
 const d=dmy(isoD(dn)),yEnd=fyOf(isoD(dn)),itEnd=dn>=fyE(yEnd)?yEnd:yEnd-1,itd=dmy(isoD(fyE(itEnd)));
 const head=[[{t:'Code'},{t:'Particulars'},{t:'Date of purchase'},{t:'Put to use'},{t:'Cost (books)',n:1},{t:'Dep. to date (books)',n:1},{t:'WDV books '+d,n:1},{t:'IT dep. claimed to '+itd,n:1},{t:'IT WDV '+itd,n:1},{t:'Status'}]];
 const t=[0,0,0,0,0],rows=[];
 const mem=groupMembers(g).slice().sort((p,q)=>String(p.code).localeCompare(String(q.code),undefined,{numeric:true}));
 for(const a of mem){const h=assetHistory(a,dn);if(!h.held)continue;
  const v=[bookCost(a),h.bookDep,h.bookWDV,h.itOk?h.itDep:'NA',h.itOk?h.itWDV:'NA'];v.forEach((x,i)=>{if(typeof x==='number')t[i]+=x});
  rows.push({k:'',id:a.id,c:[a.code,a.desc,dmy(a.acqDate),dmy(useDate(a)),...v,h.disposed?'Disposed '+dmy(a.dispDate):'Held']})}
 if(rows.length)rows.push({k:'t',c:['','Total','','',...t,'']});
 return{title:'Assets in the group — position as on '+d,head,rows,cols:10,num:[4,5,6,7,8],pdfCols:{1:{cellWidth:160}}};
}
function arModels(){
 const dn=arAsOn(),d=dmy(isoD(dn));
 if(ui.ar.type==='asset'){
  const a=state.assets.find(x=>x.id===ui.ar.asset);if(!a)return null;
  const h=assetHistory(a,dn);
  return{title:'Asset history — '+(a.code?a.code+' ':'')+a.desc+' — as on '+d,fname:slug(state.client.name)+'_Asset_'+slug(a.code||a.desc)+'.pdf',
   models:[assetKVModel(a),assetYearModel(a,dn,h),assetSumModel(a,dn,h)]};
 }
 const gl=groupList(),g=gl.find(x=>x[0]===ui.ar.group)||gl[0];
 const ms=[groupYearModel(g[0],dn),groupAssetsModel(g[0],dn)];
 if(ui.ar.detail){let first=true;for(const a of groupMembers(g[0]).slice().sort((p,q)=>String(p.code).localeCompare(String(q.code),undefined,{numeric:true}))){const h=assetHistory(a,dn);if(!h.held)continue;
  ms.push(Object.assign(assetYearModel(a,dn,h,(a.code?a.code+' — ':'')+a.desc+' · purchased '+(dmy(a.acqDate)||dmy(useDate(a)))+' · cost '+fmt(bookCost(a))),{pageBreak:first}));first=false}}
 return{title:'Group report — '+g[1]+' — as on '+d,fname:slug(state.client.name)+'_Group_'+slug(g[1])+'.pdf',models:ms};
}
function viewAR(){
 const ar=ui.ar,c=state.client;
 const assets=state.assets.slice().sort((p,q)=>String(p.code).localeCompare(String(q.code),undefined,{numeric:true}));
 if(ar.type==='asset'&&!assets.some(a=>a.id===ar.asset))ar.asset=assets[0]?assets[0].id:'';
 const gl=groupList();if(!gl.some(g=>g[0]===ar.group))ar.group='all';
 const R=arModels();
 return`<div class="stack">${sampleBanner()}
 <div class="sec-h no-print"><h2>Asset &amp; group report</h2><span class="sub">Purchase details, year-wise depreciation and WDV as on a chosen date</span><div class="right"><button class="btn pri" id="bARPdf"${R?'':' disabled'}>Download PDF</button></div></div>
 <div class="panel no-print"><div class="ctl">
  <label class="fld"><span>Report for</span><select id="arType">${opt([['asset','A single asset'],['group','A group of assets']],ar.type)}</select></label>
  ${ar.type==='asset'?`<label class="fld w2"><span>Asset</span><select id="arAsset">${opt(assets.map(a=>[a.id,(a.code?a.code+' — ':'')+a.desc]),ar.asset)}</select></label>`
  :`<label class="fld w2"><span>Group</span><select id="arGroup">${opt(gl,ar.group)}</select></label>`}
  <label class="fld"><span>WDV as on date</span><input type="date" id="arAsOn" value="${esc(ar.asOn||isoD(fyE(ui.fy)))}"></label>
  ${ar.type==='group'?`<label class="fld chk"><input type="checkbox" id="arDetail"${ar.detail?' checked':''}><span>Add year-wise schedule of each asset</span></label>`:''}
 </div></div>
 ${R?`<div class="rep-h"><h2>${esc(c.name||'Unnamed client')}</h2><div class="muted">${[c.pan&&'PAN '+c.pan,c.gstin&&'GSTIN '+c.gstin,c.status].filter(Boolean).map(esc).join(' · ')}</div><div><strong>${esc(R.title)}</strong></div></div>
 ${R.models.map(m=>`<div class="rep-sec"><h3${m.small?' style="font-size:14px"':''}>${esc(m.title)}</h3>${tableHTML(m,{click:ar.type==='group',empty:'Nothing up to this date.'})}</div>`).join('')}`
 :'<div class="tw"><div class="empty">No assets yet. Add assets in the Asset register tab.</div></div>'}
 </div>`;
}

/* ---------- file save / open / CSV ---------- */
function slug(s){return(String(s||'client').replace(/[^A-Za-z0-9]+/g,'_').replace(/^_|_$/g,'')||'client').slice(0,60)}
function download(name,text,type){const b=new Blob([text],{type});const u=URL.createObjectURL(b);const a=document.createElement('a');a.href=u;a.download=name;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(u);a.remove()},500)}
function exportCSV(){
 const cols=[];FORM.forEach(s=>s.f.forEach(([k,l])=>{if(k!=='sch2')cols.push([k,l])}));
 const blk=id=>(state.blocks.find(b=>b.id===id)||{}).name||'';
 const q=v=>{let s=String(v??'');if(/^[=+\-@\t\r]/.test(s)&&isNaN(Number(s)))s="'"+s;return'"'+s.replace(/"/g,'""')+'"'};
 const lines=[[...cols.map(c=>c[1]),'Cost as per books','Actual cost (IT)'].map(q).join(',')];
 for(const a of state.assets)lines.push([...cols.map(([k])=>k==='itBlock'?blk(a[k]):typeof a[k]==='boolean'?(a[k]?'Yes':'No'):a[k]),bookCost(a),a.itBlock?taxCost(a):''].map(q).join(','));
 download(slug(state.client.name)+'_asset_register.csv','﻿'+lines.join('\r\n'),'text/csv');
}

/* ---------- events ---------- */
let toastT;function toast(m){let t=$('.toast');if(!t){t=document.createElement('div');t.className='toast';t.setAttribute('role','status');document.body.appendChild(t)}t.textContent=m;t.hidden=false;clearTimeout(toastT);toastT=setTimeout(()=>t.hidden=true,2600)}
function armed(btn,fn){if(btn.dataset.armed==='1'){fn();return}const old=btn.textContent;btn.dataset.armed='1';btn.textContent='Click again to confirm';setTimeout(()=>{btn.dataset.armed='';btn.textContent=old},3500)}

document.addEventListener('click',e=>{
 const t=e.target.closest('button,[data-open],.tab');if(!t)return;
 if(t.classList.contains('tab')){ui.tab=t.dataset.tab;if(ui.tab!=='assets')ui.draft=null;render();return}
 if(t.dataset.open&&ui.tab==='ar'){ui.ar.type='asset';ui.ar.asset=t.dataset.open;render();window.scrollTo(0,0);return}
 if(t.dataset.open){const a=state.assets.find(x=>x.id===t.dataset.open);if(a){ui.tab='assets';ui.draft=JSON.parse(JSON.stringify(a));ui.draftBase=stable(a);ui.pending=[];render();window.scrollTo(0,0)}return}
 switch(t.id){
  case'bAdd':ui.draft=blankAsset();ui.draftBase=null;ui.pending=[];render();return;
  case'bCancel':ui.draft=null;ui.pending=[];render();return;
  case'bSaveAsset':{const d=ui.draft;if(!mayOverwrite(t,d))return;if(!has(d.desc)){toast('Enter a description');$('#f_desc').focus();return}if(!useDate(d)){toast('Enter the date of acquisition or date put to use');$('#f_acqDate').focus();return}
   if(!has(d.code)){const m=state.assets.reduce((x,a)=>Math.max(x,parseInt(String(a.code).replace(/\D/g,''))||0),0);d.code='FA-'+String(m+1).padStart(3,'0')}
   const i=state.assets.findIndex(a=>a.id===d.id);if(i>=0)state.assets[i]=d;else state.assets.push(d);ui.draft=null;touch();uploadPending(d.id);render();toast('Asset saved');return}
  case'bDup':{const c=JSON.parse(JSON.stringify(ui.draft));c.id=uid();c.code='';c.serial='';c.verifications=[];c.dispDate='';c.saleProceeds='';ui.draft=c;ui.draftBase=null;ui.pending=[];render();toast('Copy created — enter code and save');return}
  case'bDel':armed(t,()=>{state.assets=state.assets.filter(a=>a.id!==ui.draft.id);ui.draft=null;touch();render();toast('Asset deleted')});return;
  case'bAddV':ui.draft.verifications=ui.draft.verifications||[];ui.draft.verifications.push({date:todayISO(),by:'',status:'Found',remarks:''});render();return;
  case'bAddBlock':{const id='b'+uid();state.blocks.push({id,name:'New block',rate:15});touch();render();return}
  case'bCSV':exportCSV();return;
  case'bPDF':downloadPDF();return;
  case'bDtStart':{const p=dtGet(ui.fy-1);dtEnsure(ui.fy);touch();render();if(p&&(p.items||[]).length)toast('Rows carried from FY '+fyL(ui.fy-1)+' — enter closing differences');return}
  case'bDtAdd':dtEnsure(ui.fy).items.push({desc:'',type:'DTA',open:'',close:'',rec:true});touch();render();return;
  case'bDtCopy':{const r=dtEnsure(ui.fy),p=dtGet(ui.fy-1);(p.items||[]).forEach(i=>{if(!r.items.some(x=>x.desc===i.desc))r.items.push({desc:i.desc,type:i.type,open:i.close,close:'',rec:i.rec})});touch();render();toast('Rows carried forward with opening = last year closing');return}
  case'bDtClear':armed(t,()=>{delete state.dt[ui.fy];touch();render()});return;
  case'bDtPdf':makePDF('Deferred tax computation — FY '+fyL(ui.fy)+' (AY '+fyL(ui.fy+1)+')',dtModels(ui.fy),slug(state.client.name)+'_Deferred_tax_FY'+fyL(ui.fy)+'.pdf');return;
  case'bARPdf':{const R=arModels();if(R)makePDF(R.title,R.models,R.fname);return}
  case'bARAsset':{ui.ar.type='asset';ui.ar.asset=ui.draft.id;ui.draft=null;ui.tab='ar';render();window.scrollTo(0,0);return}
  case'bPrint':window.print();return;
 }
 if(t.dataset.dtdel!==undefined){dtGet(ui.fy).items.splice(+t.dataset.dtdel,1);touch();render();return}
 if(t.dataset.delv!==undefined){ui.draft.verifications.splice(+t.dataset.delv,1);render();return}
 if(t.dataset.delblock){state.blocks=state.blocks.filter(b=>b.id!==t.dataset.delblock);delete state.client.itOpening[t.dataset.delblock];touch();render();return}
});
document.addEventListener('input',e=>{
 const el=e.target,v=el.type==='checkbox'?el.checked:el.value;
 if(el.dataset.f){const k=el.dataset.f;ui.draft[k]=v;
  if(k==='sch2'&&v){const p=SCH2.find(s=>s[0]===v);if(p){ui.draft.usefulLife=p[1];ui.draft.bookBasis='life';$('#f_usefulLife').value=p[1];$('#f_bookBasis').value='life'}}
  if(k==='assetClass'){const b=CLASS_BLOCK[v];if(v.startsWith('Land')){ui.draft.itBlock='';ui.draft.bookMethod='NONE'}else if(b&&state.blocks.some(x=>x.id===b))ui.draft.itBlock=b;$('#f_itBlock').value=ui.draft.itBlock;$('#f_bookMethod').value=ui.draft.bookMethod}
  updateCalc();return}
 if(el.dataset.v){const[i,k]=el.dataset.v.split(':');ui.draft.verifications[+i][k]=v;return}
 if(el.dataset.c){const k=el.dataset.c;state.client[k]=k==='startFY'?parseInt(v):v;state.sample=false;touch();if(k==='startFY'||k==='newRegime')render();else headerStatus();return}
 if(el.dataset.b){const[id,k]=el.dataset.b.split(':');const b=state.blocks.find(x=>x.id===id);b[k]=k==='rate'?n(v):v;touch();return}
 if(el.dataset.op){state.client.itOpening[el.dataset.op]=el.value===''?'':n(el.value);touch();return}
 if(el.dataset.ceased){const[y,b]=el.dataset.ceased.split(':');const c=state.client.itCeased;c[y]=c[y]||{};if(v)c[y][b]=true;else delete c[y][b];touch();render();return}
 if(el.dataset.rep){ui.rep[el.dataset.rep]=v;render();return}
 if(el.id==='q'){ui.q=v;const pos=el.selectionStart;render();const q=$('#q');q.focus();q.setSelectionRange(pos,pos);return}
 if(el.id==='fcls'){ui.cls=v;render();return}
 if(el.id==='fst'){ui.st=v;render();return}
 if(el.id==='allYears'){ui.allYears=v;render();return}
 if(el.id==='fySel'){ui.fy=parseInt(v);ui.ar.asOn='';render();return}
 if(el.dataset.dt){dtGet(ui.fy)[el.dataset.dt]=el.value;touch();dtRefresh();const pr=$('#dtPreset');if(pr){const r=dtGet(ui.fy),k=[n(r.base),n(r.sc),n(r.cess)].join('|');pr.value=DT_PRESETS.some(p=>p[0]===k)?k:''}return}
 if(el.dataset.dti){const[i,k]=el.dataset.dti.split(':');dtGet(ui.fy).items[+i][k]=v;touch();dtRefresh();return}
 if(el.id==='dtPreset'){if(v){const[b,sc,ce]=v.split('|');Object.assign(dtGet(ui.fy),{base:+b,sc:+sc,cess:+ce});touch();render()}return}
 if(el.id==='arType'){ui.ar.type=v;render();return}
 if(el.id==='arAsset'){ui.ar.asset=v;render();return}
 if(el.id==='arGroup'){ui.ar.group=v;render();return}
 if(el.id==='arDetail'){ui.ar.detail=v;render();return}
});
document.addEventListener('change',e=>{if(e.target.id==='arAsOn'){const v=e.target.value;if(dnum(v)&&fyOf(v)>=state.client.startFY){ui.ar.asOn=v;render()}else toast('Choose a date on or after 01.04.'+state.client.startFY)}});
window.addEventListener('beforeunload',e=>{if(ui.dirty){e.preventDefault();e.returnValue=''}});

