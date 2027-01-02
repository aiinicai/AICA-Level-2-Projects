/* Joins everything into one offline HTML file. Run: npm install, then npm run build, then npm test */
import * as e from 'esbuild';import fs from 'fs';import path from 'path';fs.mkdirSync('out',{recursive:true});import {execSync} from 'child_process';
const S=path.resolve('runtime');
const pl={name:'s',setup(b){const m={'#runtime':'sdk.ts','#runtime/client':'client.tsx','#runtime/fields':'fields.ts','drizzle-orm':'orm.ts','drizzle-orm/sqlite-core':'core.ts'};
b.onResolve({filter:/^(#runtime|drizzle-orm)/},a=>({path:path.join(S,m[a.path])}));b.onResolve({filter:/^exceljs$/},()=>({path:path.resolve('node_modules/exceljs/dist/exceljs.min.js')}));b.onLoad({filter:/theme\.css$/},()=>({contents:'',loader:'js'}))}};
await e.build({entryPoints:['server/src/actions.ts'],bundle:true,format:'esm',platform:'node',outfile:'out/actions.mjs',plugins:[pl]});
fs.writeFileSync('out/ctx.ts',"export * as R from '../server/src/reader';export {ctx} from '../runtime/sdk';export {Actions} from '../server/src/actions';");
await e.build({entryPoints:['out/ctx.ts'],bundle:true,format:'esm',platform:'node',outfile:'out/t.mjs',plugins:[pl]});
await e.build({entryPoints:['client/src/main.tsx'],bundle:true,minify:true,format:'iife',jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'},outfile:'out/app.js',plugins:[pl]});
execSync('npx @tailwindcss/cli -i client/src/theme.css -o out/app.css --minify --cwd .',{stdio:'pipe'});
const css=fs.readFileSync('out/app.css','utf8').replace(/@import url\([^)]*\);?|@import\s*"https[^"]*";?/g,''),js=fs.readFileSync('out/app.js','utf8').replace(/<\/script/gi,'<\\/script');
fs.writeFileSync('../AI_Fraud_Red_Flag_Scanner.html',`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'"><title>AI Fraud Red-Flag Scanner</title><style>${css}</style></head><body><div data-generated-space-root></div><script>${js}</script></body></html>`);console.log('ok',js.length);
