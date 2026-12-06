import json, re, sys
sys.path.insert(0, __import__('os').path.dirname(__file__))
from hsn_aliases_source import A
SRC=sys.argv[1]  # path to bharat-mcp data/hsn_sac.json (built from GST portal HSN_SAC.xlsx)
OUT=__import__('os').path.join(__import__('os').path.dirname(__file__), '..', 'assets', 'data')
d=json.load(open(SRC))
def clean(s):
    s=re.sub(r'\s+',' ',s).strip()
    s=re.sub(r'\s+([,;:.)])',r'\1',s)
    s=re.sub(r'([,;:])(?=\S)',r'\1 ',s)
    s=s.strip(' -:;,.')
    letters=[c for c in s if c.isalpha()]
    if letters and sum(c.isupper() for c in letters)>0.6*len(letters):
        s=s.lower()
    return s[:1].upper()+s[1:]
goods=[[c,clean(p[-1])] for c,p in d['goods']]
services=[[c,clean(p[-1])] for c,p in d['services']]
codes={c for c,_ in goods}|{c for c,_ in services}
gd=dict(goods); sd=dict(services)
aliases=[]; bad=0
for label,terms,cs in A:
    ok=[]
    for c in cs.split():
        if c in codes or any(k.startswith(c) for k in codes): ok.append(c)
        else: print('MISSING',label,c); bad+=1
    if ok: aliases.append({'label':label,'terms':[t.replace('_',' ') for t in terms.split()],'codes':ok})
src=d['source']
json.dump({'_note':'Official GST portal HSN/SAC master (HSN_SAC.xlsx), via the bharat-mcp package (MIT). Codes and descriptions as published.',
  'source':{'name':src['name'],'url':src['url'],'downloaded':src['downloaded']},
  'goods':goods,'services':services},open(f'{OUT}/hsn_master.json','w'),ensure_ascii=False,separators=(',',':'))
json.dump({'_note':'Everyday / Hindi / Hinglish names mapped to HSN or SAC code prefixes. Edit freely: add terms or codes. Codes must exist in hsn_master.json.','aliases':aliases},
  open(f'{OUT}/hsn_aliases.json','w'),ensure_ascii=False,indent=1)
print('aliases',len(aliases),'missing',bad)
for label,terms,cs in A:
    for c in cs.split():
        if len(c)==6 and c in gd: print(f'  {label[:28]:28} {c} {gd[c][:70]}')
        elif len(c)==4 and c in gd: print(f'  {label[:28]:28} {c} {gd[c][:70]}')
        elif c in sd: print(f'  {label[:28]:28} {c} {sd[c][:70]}')
