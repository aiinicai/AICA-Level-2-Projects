from decimal import Decimal
from core.engine import fields, AMOUNTS, Blocked

def verify_amounts(original, output, ext, finance):
    if ext=='.pdf': return 0
    a=[(k,v) for k,v in fields(original,ext) if k in AMOUNTS and v not in (None,'')]
    b=[(k,v) for k,v in fields(output,ext) if k in AMOUNTS and v not in (None,'')]
    if len(a)!=len(b): raise Blocked('Output financial row count mismatch')
    for (k,v),(j,w) in zip(a,b):
        if k!=j or Decimal(finance.transform(v) if finance else str(v))!=Decimal(str(w)):
            raise Blocked('Output financial value mismatch')
    return len(a)
