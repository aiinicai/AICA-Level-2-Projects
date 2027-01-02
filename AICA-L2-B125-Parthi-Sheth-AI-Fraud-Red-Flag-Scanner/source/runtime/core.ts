/* Table definitions for the in-memory database. */
const col=()=>{const c:any={d:undefined,ai:false,pk:false};for(const m of ['notNull'])c[m]=()=>c;c.primaryKey=(o:any)=>{c.pk=true;c.ai=!!o?.autoIncrement;return c};c.default=(v:any)=>{c.d=()=>v;return c};c.$defaultFn=(f:any)=>{c.d=f;return c};return c};
export const integer=(..._:any[])=>col(),real=(..._:any[])=>col(),text=(..._:any[])=>col();
export const sqliteTable=(name:string,cols:any)=>{for(const k in cols)cols[k].k=k;return Object.assign({},cols,{__n:name,__c:cols})};
