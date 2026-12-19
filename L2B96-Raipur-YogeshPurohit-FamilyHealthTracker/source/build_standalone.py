import re
src=open('health-file.html',encoding='utf8').read()
pl=open('t/node_modules/pdf-lib/dist/pdf-lib.min.js',encoding='utf8').read()
xl=open('t/node_modules/xlsx/dist/xlsx.full.min.js',encoding='utf8').read()
def rep(a,b):
    global src
    assert a in src,a[:60]
    src=src.replace(a,b,1)
# 1 inline libraries (works fully offline)
rep('<script src="https://cdnjs.cloudflare.com/ajax/libs/pdf-lib/1.17.1/pdf-lib.min.js"></script>','<script>\n'+pl+'\n</script>')
rep('<script src="https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js"></script>','<script>\n'+xl+'\n</script>')
# 2 no network at all
csp='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; media-src blob:; connect-src \'none\'; form-action \'none\'; base-uri \'none\'">'
k=src.index('</style>')+len('</style>')
head,body=src[:k],src[k:]
src='<!doctype html>\n<html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'+csp+'<style>*,*::before,*::after{box-sizing:border-box}html{-webkit-text-size-adjust:100%}body{margin:0}</style>'+head+'</head><body>'+body+'</body></html>'
# 3 saving files without the claude.ai viewer
rep("try{dl=await window.claude?.use('downloads')}catch(e){dl=null}","try{dl=await window.claude?.use('downloads')}catch(e){dl=null}\n if(!dl)dl={save:saveFileLocal};")
rep("async function offer(filename,data){","""async function saveFileLocal({filename,data}){
 const mime=/\\.pdf$/i.test(filename)?'application/pdf':/\\.xlsx$/i.test(filename)?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'application/json';
 const blob=data instanceof Blob?data:new Blob([data],{type:mime});
 const cap=window.Capacitor&&window.Capacitor.Plugins;
 if(cap&&cap.Filesystem&&cap.Share){
  const b64=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(String(r.result).split(',')[1]);r.onerror=no;r.readAsDataURL(blob)});
  const safe=String(filename).replace(/[\\\\/:*?"<>|\\n\\r]+/g,'_').slice(0,80)||'file';
  let w;try{w=await cap.Filesystem.writeFile({path:safe,data:b64,directory:'CACHE'})}catch(e){const x=new Error('write: '+(e&&e.message||e));throw x}
  try{await cap.Share.share({title:safe,files:[w.uri],dialogTitle:safe})}catch(e){const m=String(e&&e.message||e);if(/cancel/i.test(m)){const x=new Error('cancelled');x.code='declined';throw x}const x=new Error('share: '+m);throw x}
  return}
 const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download=filename;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),30000)
}
async function offer(filename,data){""")
# 4 privacy text: no internet load now
rep("PDF और Excel बनाने वाले हिस्से (pdf-lib, SheetJS) cdnjs.cloudflare.com से लोड होते हैं। उस साइट को आपका IP पता दिख सकता है, आपका कोई हेल्थ डेटा नहीं जाता।","यह ऐप इंटरनेट इस्तेमाल ही नहीं करता। PDF और Excel बनाने वाले हिस्से ऐप के अंदर ही हैं, इसलिए कोई साइट आपका IP पता भी नहीं देखती।")
rep("The PDF and Excel makers (pdf-lib, SheetJS) load from cdnjs.cloudflare.com. That site may see your IP address; none of your health data is sent.","This app does not use the internet at all. The PDF and Excel makers are built into the app, so no site even sees your IP address.")
rep("['इंटरनेट की एक बात'","['इंटरनेट'")
rep("'One thing about the internet'","'Internet'")
# 5 Android back button
rep("\n})();\n</script>","\n try{const A=window.Capacitor&&window.Capacitor.Plugins&&window.Capacitor.Plugins.App;if(A)A.addListener('backButton',()=>{if(!locked&&tab!=='menu'){tab='menu';polEdit=null;remEdit=null;render();scrollTo(0,0)}else A.exitApp()})}catch(e){}\n})();\n</script>")
open('dist/FamilyHealthTracker.html','w',encoding='utf8').write(src)
print(len(src)//1024,'KB')
