export const actionFields=<_T,>()=>new Proxy({},{get:()=>new Proxy({},{get:()=>({})})}) as any;
