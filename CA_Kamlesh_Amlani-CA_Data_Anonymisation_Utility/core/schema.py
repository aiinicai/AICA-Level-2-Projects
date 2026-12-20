"""Explicit synthetic tax profiles; official layouts are not inferred."""
from decimal import Decimal

def classify(obj, ext):
    if ext == '.txt' and obj and obj[0] == ['pan','name','amount']:
        return 'synthetic_26as_flat'
    if ext == '.json' and isinstance(obj,dict) and set(obj)=={'pan','name','amount'}:
        return 'synthetic_tax_json_flat'  # AIS and TIS cannot be distinguished here
    return 'generic_explicit_fields'

def reconcile_groups(groups, finance):
    """Explicit user-selected groups of source indexes (1-based), not inferred matches."""
    from core.engine import Blocked, AMOUNTS, fields
    from decimal import localcontext
    results=[]
    with localcontext() as ctx:
        ctx.prec=100
        for group in groups:
            if len(group)<2: raise Blocked('Select at least two sources for reconciliation')
            totals=[]
            for ext,obj,field in group:
                if field not in AMOUNTS or ext in ('.pdf','.docx','.pptx'): raise Blocked('Unsupported reconciliation field')
                values=[Decimal(str(v)) for k,v in fields(obj,ext) if k==field and v not in (None,'')]
                if not values or not all(v.is_finite() for v in values): raise Blocked('Missing or invalid reconciliation amounts')
                totals.append((sum(values),sum(Decimal(finance.transform(v)) for v in values) if finance else sum(values)))
            if len(set(totals))!=1: raise Blocked('Explicit cross-source reconciliation mismatch')
            results.append({'status':'matched','source_count':len(group)})
    return results
