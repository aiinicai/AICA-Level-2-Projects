"""Masks names and numbers in a question (and reconciliation results) before it is given to an AI assistant,
and puts them back in the reply. Nothing is sent anywhere by this tool."""
import re

PROMPT=('You are helping an Indian Chartered Accountant with GST reconciliation and GSTR-9 / GSTR-9C preparation. '
    'Names and numbers are replaced by codes in square brackets; keep the codes exactly as they are. '
    'Use only the figures given, say when something cannot be concluded from them, and do not invent facts or legal references.')
OBSERVE=('Write an observation note: (1) a short overall conclusion, (2) for each material discrepancy, the likely causes, the documents '
    'to verify and the suggested action, (3) points to raise with the client.')
SUFFIX=r'[\s,]*\(?\b(?:private|pvt|limited|ltd|llp)\b\.?\)?'

def results_text(last):
    lines=[f"Reconciliation: {last['title']}",f"Result: {last['status']}",'','Summary tables (Rs):']
    for t in last['tables']:
        if len(t['rows'])>20: continue
        lines+=['',t['title'],' | '.join(t['head'])]+[' | '.join(f'{c:,.2f}' if isinstance(c,float) else str(c) for c in r) for r in t['rows']]
    lines+=['','Discrepancies (point | item | details | status | my remarks):']+[' | '.join(x) for x in last['review']]
    return '\n'.join(lines)

def build(question,lasts,extra=''):
    """-> (masked text, {code: real value})"""
    names={}; docs=set()
    for x in lasts:
        for n in x['names']:
            if n: names[str(n).strip()]='NAME'
        docs.update(str(n).strip() for n in x.get('docs',[]) if n)
    for n in re.split(r'[\n;]+',str(extra)):
        if len(n.strip())>1: names[n.strip()]='NAME'
    for n in list(names):
        short=re.sub(SUFFIX,'',n,flags=re.I).strip(' .,-&')
        if len(short)>3 and short.lower()!=n.lower(): names.setdefault(short,'NAME')
    body=[str(question).strip() or OBSERVE]
    body+=[results_text(x) for x in lasts]
    text='\n\n'.join(body); table={}
    def hide(value,kind):
        for k,v in table.items():
            if v.lower()==value.lower(): return k
        k=f'[{kind}{len(table)+1}]'; table[k]=value; return k
    def sub(pattern,kind,flags=0):
        nonlocal text
        text=re.sub(pattern,lambda m:hide(m.group(0),kind),text,flags=flags)
    sub(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+','EMAIL')
    sub(r'\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]{3}\b','GSTIN',re.I)
    sub(r'\b[A-Z]{5}\d{4}[A-Z]\b','PAN',re.I)
    for n in sorted(names,key=len,reverse=True):
        if len(n)>1: sub(r'(?<![\w\[])'+re.escape(n)+r'(?![\w\]])','NAME',re.I)
    sub(r'\b[A-Za-z]{2,}/[\w/-]*\d{2,}[\w/-]*','DOC')                       # bill numbers such as ABC/0123
    for n in sorted(docs,key=len,reverse=True):
        if len(n)>=3 and re.search(r'\d',n) and not re.fullmatch(r'(19|20)\d\d(-\d\d)?',n):
            sub(r'(?<![\w\[.,/-])'+re.escape(n)+r'(?![\w\]/-]|[.,]\d)','DOC',re.I)
    sub(r'(?<![\d.,])(?:\+91[\s-]?)?[6-9]\d{9}(?![\d.,]\d)(?!\d)','PHONE')
    sub(r'(?<![\d.,])\d{9,18}(?!\d|[.,]\d)','NUMBER')                        # account and similar long numbers
    return PROMPT+'\n\n'+text,table

def restore(text,table):
    for k,v in table.items(): text=text.replace(k,v)
    return text
