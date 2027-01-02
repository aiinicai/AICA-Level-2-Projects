/* The few query helpers that the actions use. */
export const eq=(c:any,v:any)=>(r:any)=>r[c.k]===v; export const asc=(c:any)=>c;
