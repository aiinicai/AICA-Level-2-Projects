import {QueryClient} from "@tanstack/react-query"; import {ctx} from "./sdk"; import {Actions} from "../server/src/actions";
export const spaceQueryClient=new QueryClient(); export const SafeAreaTopScrim=(_:any)=>null;
export const createActionClient=<_T,>()=>new Proxy({},{get:(_,k:string)=>async(a:any={})=>(Actions as any)[k].handler(ctx,(Actions as any)[k].request.parse(a??{}))}) as any;
export type ApiRequest=any; export type ApiResponse<A=any,B=any>=any;
import {dump,restore} from "./sdk";
export const exportStore=()=>JSON.stringify({app:"fraud-red-flag-scanner",v:1,...dump()}); export const importStore=(t:string)=>{try{const j=JSON.parse(t);if(j.app!=="fraud-red-flag-scanner"||!Array.isArray(j.store?.transactions))return false;restore(j);return true}catch{return false}};
