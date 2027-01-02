/* Small in-memory database and action layer. It replaces the Muse runtime, so the tool runs as one file. */
export * as z from "zod"; export const defineAction=(x:any)=>x; export type ActionsModule=any; export type Ctx=any;
const store:any={},seq:any={}; const T=(t:any)=>store[t.__n]??=[];
const q=(run:()=>any)=>{const o:any={then:(a:any,b:any)=>Promise.resolve().then(run).then(a,b)};return o};
const db={select:(f?:any)=>({from:(t:any)=>{let w:any=null,ord:any[]=[],lim=Infinity;const o:any=q(()=>{let r=T(t).filter((x:any)=>!w||w(x));if(ord.length)r=[...r].sort((a:any,b:any)=>{for(const c of ord){if(a[c.k]<b[c.k])return -1;if(a[c.k]>b[c.k])return 1}return 0});return r.slice(0,lim).map((x:any)=>({...x}))});o.where=(x:any)=>(w=x,o);o.orderBy=(...c:any[])=>(ord=c,o);o.limit=(n:number)=>(lim=n,o);return o}}),
insert:(t:any)=>({values:(v:any)=>{let up:any=null;const o:any=q(()=>{for(const r of Array.isArray(v)?v:[v]){const n:any={};for(const k in t.__c)n[k]=r[k]!==undefined?r[k]:t.__c[k].ai?(seq[t.__n]=(seq[t.__n]||0)+1):t.__c[k].d?.();const pk=Object.keys(t.__c).find(k=>t.__c[k].pk)!;const ex=T(t).find((x:any)=>x[pk]===n[pk]);if(ex&&up)Object.assign(ex,up.set);else T(t).push(n)}});o.onConflictDoUpdate=(u:any)=>(up=u,o);return o}}),
delete:(t:any)=>{const o:any=q(()=>{store[t.__n]=[]});o.where=(w:any)=>q(()=>{store[t.__n]=T(t).filter((x:any)=>!w(x))});return o}};
export const ctx:any={db:()=>db,invalidateQueries(){},inference:{complete:async()=>{throw new Error('offline')}}};
export const dump=()=>({store,seq}); export const restore=(j:any)=>{for(const k in store)delete store[k];for(const k in seq)delete seq[k];Object.assign(store,j.store);Object.assign(seq,j.seq)};
