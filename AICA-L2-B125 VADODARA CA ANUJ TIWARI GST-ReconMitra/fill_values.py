"""Store calculated results beside every formula, so the workbook shows figures even where nothing recalculates it.
Covers only the functions this tool writes. The formulas stay, and Excel still recalculates them."""
import re, zipfile, os
from decimal import Decimal, ROUND_HALF_UP
from xml.sax.saxutils import escape
import openpyxl
from openpyxl.utils import range_boundaries, get_column_letter

TOK=re.compile(r'''\s*(?:(?P<str>"(?:[^"]|"")*")|(?P<ref>(?:(?:'[^']+'|[A-Za-z_][A-Za-z0-9_]*)!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)|(?P<num>\d+(?:\.\d+)?)|(?P<fn>[A-Z]+)\(|(?P<op><>|<=|>=|[-+*/&=<>(),]))''')
n0=lambda v: 0 if v in (None,'') else v
flat=lambda a: [y for x in a for y in (x if isinstance(x,list) else [x])]
nums=lambda a: [x for x in flat(a) if isinstance(x,(int,float)) and not isinstance(x,bool)]
def same(a,b):
    if isinstance(a,str) or isinstance(b,str): return str('' if a is None else a).lower()==str('' if b is None else b).lower()
    return n0(a)==n0(b)
def meets(v,c):
    if isinstance(c,str) and c.startswith('<>'): return not same(v,c[2:])
    return same(v,c)

class Book:
    def __init__(self,wb): self.wb=wb; self.cache={}; self.ranges={}; self.found={}
    def cell(self,s,ref):
        k=(s,ref)
        if k not in self.cache:
            v=self.wb[s][ref].value
            self.cache[k]=self.formula(s,v) if isinstance(v,str) and v.startswith('=') else v
        return self.cache[k]
    def ref(self,s,text):
        if '!' in text: s,text=text.rsplit('!',1); s=s.strip("'")
        text=text.replace('$','')
        if ':' not in text: return self.cell(s,text)
        k=(s,text)
        if k not in self.ranges:
            a,b,c,d=range_boundaries(text)
            self.ranges[k]=[self.cell(s,get_column_letter(x)+str(y)) for y in range(b,d+1) for x in range(a,c+1)]
        return self.ranges[k]
    def places(self,values,c):
        """Positions in a range that meet a criterion, the same as testing each with meets()"""
        if not isinstance(c,str) or c.startswith('<>'): return {i for i,y in enumerate(values) if meets(y,c)}
        k=id(values)
        if k not in self.found:
            ix=self.found[k]={}
            for i,y in enumerate(values): ix.setdefault(str('' if y is None else y).lower(),set()).add(i)
        return self.found[k].get(c.lower(),set())
    def formula(self,s,text):
        t=[]; i=1
        while i<len(text):
            m=TOK.match(text,i)
            if not m: raise ValueError('Cannot calculate '+text)
            t.append((m.lastgroup,m.group(m.lastgroup))); i=m.end()
        pos=[0]
        def peek(): return t[pos[0]][1] if pos[0]<len(t) and t[pos[0]][0]=='op' else None
        def take(): pos[0]+=1; return t[pos[0]-1]
        def compare():
            a=join()
            while peek() in ('=','<>','<','>','<=','>='):
                o=take()[1]; a_,b=a,join()
                a=(lambda a_=a_,b=b,o=o: (same(a_(),b()) if o=='=' else not same(a_(),b()) if o=='<>' else {'<':lambda x,y:x<y,'>':lambda x,y:x>y,'<=':lambda x,y:x<=y,'>=':lambda x,y:x>=y}[o](n0(a_()),n0(b()))))
            return a
        def join():
            a=add()
            while peek()=='&':
                take(); a_,b=a,add(); a=(lambda a_=a_,b=b: txt(a_())+txt(b()))
            return a
        def txt(v): return '' if v is None else str(int(v)) if isinstance(v,float) and v==int(v) else str(v)
        def add():
            a=mul()
            while peek() in ('+','-'):
                o=take()[1]; a_,b=a,mul(); a=(lambda a_=a_,b=b,o=o: n0(a_())+n0(b()) if o=='+' else n0(a_())-n0(b()))
            return a
        def mul():
            a=unit()
            while peek() in ('*','/'):
                o=take()[1]; a_,b=a,unit(); a=(lambda a_=a_,b=b,o=o: n0(a_())*n0(b()) if o=='*' else n0(a_())/n0(b()))
            return a
        def unit():
            kind,v=take()
            if kind=='str': return lambda: v[1:-1].replace('""','"')
            if kind=='num': return lambda: float(v)
            if kind=='ref': return lambda: self.ref(s,v)
            if v=='-': a=unit(); return lambda: -n0(a())
            if v=='(': a=compare(); take(); return a
            args=[]
            while peek()!=')':
                args.append(compare())
                if peek()==',': take()
            take(); return lambda: call(v,args)
        def call(f,a):
            if f=='IF': return a[1]() if a[0]() else a[2]()
            if f=='IFERROR':
                try: return a[0]()
                except (ValueError,ZeroDivisionError,IndexError): return a[1]()
            x=[g() for g in a]
            if f=='SUM' or f=='SUMPRODUCT': return sum(nums(x))
            if f=='AND': return all(x)
            if f=='OR': return any(x)
            if f=='ABS': return [abs(n0(y)) for y in x[0]] if isinstance(x[0],list) else abs(n0(x[0]))
            if f=='MAX': return max(nums(x),default=0)
            if f=='MIN': return min(nums(x),default=0)
            if f=='ROUND': return float(Decimal(str(n0(x[0]))).quantize(Decimal(1).scaleb(-int(x[1])),ROUND_HALF_UP))
            if f=='COUNTIF': return len(self.places(x[0],x[1]))
            if f=='SUMIFS':
                hit=set.intersection(*[self.places(x[j],x[j+1]) for j in range(1,len(x),2)])
                return sum(n0(x[0][i]) for i in sorted(hit) if i<len(x[0]) and not isinstance(x[0][i],str))
            if f=='MATCH': return next((i+1 for i,y in enumerate(x[1]) if same(y,x[0])),None) or _fail()
            if f=='INDEX': return x[0][int(x[1])-1]
            raise NotImplementedError(f)
        def _fail(): raise ValueError('not found')
        return compare()()

def xml(ref,attrs,formula,v):
    attrs=re.sub(r'\s+t="[^"]*"','',attrs)
    if isinstance(v,bool): t,val=' t="b"',int(v)
    elif isinstance(v,str): t,val=' t="str"',escape(v)
    else: t,val='',repr(round(float(n0(v)),9))
    return f'<c r="{ref}"{attrs}{t}><f>{formula}</f><v>{val}</v></c>'

def fill(path):
    wb=openpyxl.load_workbook(path); book=Book(wb); tmp=path+'.tmp'
    sheets={f'xl/worksheets/sheet{i}.xml':ws.title for i,ws in enumerate(wb.worksheets,1)}
    cell=re.compile(r'<c r="([A-Z]+\d+)"([^>]*)><f>(.*?)</f><v\s*(?:/>|>[^<]*</v>)</c>',re.S)
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as out:
        for item in z.infolist():
            data=z.read(item.filename)
            if item.filename in sheets:
                s=sheets[item.filename]
                data=cell.sub(lambda m: xml(m[1],m[2],m[3],book.cell(s,m[1])),data.decode('utf-8')).encode('utf-8')
            out.writestr(item,data)
    os.replace(tmp,path)
