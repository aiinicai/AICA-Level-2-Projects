"""Explicit synthetic ledger reconciliation; no inferred official schema."""
from decimal import Decimal
from core.engine import Blocked, Finance

def reconcile(rows, finance):
    """Rows contain explicitly selected detail amounts and one declared total."""
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec=100
        details=[Decimal(str(x)) for x in rows['details']]
        total=Decimal(str(rows['total']))
        if not details or not all(x.is_finite() for x in details+[total]):
            raise Blocked('Invalid reconciliation values')
        if sum(details)!=total: raise Blocked('Source total mismatch')
        transformed=[Decimal(finance.transform(x)) for x in details]
        target=Decimal(finance.transform(total))
        if sum(transformed)!=target: raise Blocked('Transformed total mismatch')
        return {'status':'matched','detail_count':len(details)}

def restore_amount(value, finance):
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec=100
        result=Decimal(str(value))/finance.factor
        if not result.is_finite() or result.quantize(Decimal('.01'))!=result:
            raise Blocked('Amount cannot be restored exactly to cents')
        if Decimal(finance.transform(result))!=Decimal(str(value)):
            raise Blocked('Amount round-trip mismatch')
        return str(result)
