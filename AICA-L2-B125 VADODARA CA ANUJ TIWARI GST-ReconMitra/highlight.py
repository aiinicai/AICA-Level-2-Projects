"""Colours every cell where a difference arises. The colouring is live: it follows the formula results."""
import re
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import PatternFill, Font
from openpyxl.utils import get_column_letter as CL

STYLE=dict(fill=PatternFill('solid',bgColor='F8CBAD'),font=Font(color='8A1C12',bold=True))
COLUMN=re.compile(r'less books|less 3B|^Difference|^Unexplained|^Un-?reconciled',re.I)   # column headings
ROW=re.compile(r'^\s*(Difference|Unexplained|Un-?reconciled|Control:|3B less|GSTR-1 less|Month-wise GSTR-1 less|Net 4C less)',re.I)

def apply(wb):
    for ws in wb:
        cells=set(); words=set()
        rows=list(ws.iter_rows())
        for n,row in enumerate(rows):
            for c in row:
                v=c.value
                if not isinstance(v,str): continue
                if c.column<=2 and ROW.search(v):                                   # a difference row
                    cells.update((x.row,x.column) for x in row[c.column:])
                elif len(v)<60 and COLUMN.search(v):                                # a difference column
                    for below in rows[n+1:]:
                        if all(x.value is None for x in below): break
                        cells.add((below[0].row,c.column))
                if re.search(r'"Differs"|^=COUNTIF\(.*"Differs"|^(Differs|Tax differs|Number differs)$',v): words.add((c.row,c.column))
        head=None
        for row in rows:                                                            # every cell under a "Result" heading
            found=[c.column for c in row if c.value=='Result']
            if found: head=found[0]
            elif head:
                words.update((c.row,c.column) for c in row if c.column==head and c.value)
        for keys,rule in ((cells,'AND(ISNUMBER({a}),ABS(N({a}))>1)'),(words,'OR({a}="Differs",{a}="Tax differs",{a}="Number differs",AND(ISNUMBER(SEARCH("month(s) differ",{a})),LEFT({a},2)<>"0 "),ISNUMBER(SEARCH("comparison required",{a})))')):
            for col in sorted({k[1] for k in keys}):
                run=sorted(r for r,c in keys if c==col)
                start=prev=run[0]
                for r in run[1:]+[None]:
                    if r!=prev+1 if r else True:
                        a=f'{CL(col)}{start}'
                        ws.conditional_formatting.add(f'{a}:{CL(col)}{prev}',FormulaRule(formula=[rule.format(a=a)],**STYLE))
                        start=r
                    prev=r
