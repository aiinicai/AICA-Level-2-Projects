"""Optional demo shortcut for the supplied independent fictional fixture only."""
import json
from pathlib import Path
from .engine import FACTS
from .store import lakh

def apply_fixture_evidence(e,path):
    p=Path(path)
    if p.stat().st_size>200000:raise ValueError('Invalid fixture evidence file.')
    d=json.loads(p.read_text(encoding='utf-8'))
    if d.get('purpose')!='PEERLENS SYNTHETIC FIXTURE V0.5':raise ValueError('Use the supplied demo evidence file.')
    if {r['source']:r['hash'] for r in e.rows}!=d['source_hashes']:raise ValueError('Imported population must exactly match the supplied 15 fictional files.')
    c=e.counts()
    if c!={'raw':d['raw'],'unique':d['unique_udin'],'clients':d['clients'],'engagements':d['eligible'],'groups':d['groups'],'exceptions':d['unresolved']}:raise ValueError('Fixture is modified or incomplete. Use manual correction/confirmation instead.')
    if e.s.project()['review_start']!='2022-04-01' or e.s.project()['review_end']!='2025-03-31' or len(e.s.partners())!=5 or len(e.s.branches())!=3:raise ValueError('Use the original demo masters for the supplied fixture evidence.')
    for item in d['corrections']:
        r=next(r for r in e.rows if r['udin']==item['udin'])
        changes={item['field']:item['value']} if 'field' in item else {'confirmed_revoked':True}
        e.correction(r['id'],changes,'Independent synthetic fixture declaration; underlying engagement confirmed where revoked.')
    a=d['after_resolution'];c=e.counts()
    if any(c[k]!=a[k2] for k,k2 in [('engagements','eligible'),('clients','clients'),('groups','groups'),('exceptions','exceptions')]):raise ValueError('Fixture reconciliation failed; review individual exceptions.')
    for row,rev in zip(e.s.finance(),d['revenue_lakh']):
        data={k:lakh(row[k]) for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise')};data['revenue_from_assurance_clients']=str(rev);data['staff']=str(row['staff'] or '');data['articles']=str(row['articles'] or '');e.s.finance_save(row['fy'],data)
    for p,y,n in a['partner_year']:e.set_recon(p,y,n,'Independent synthetic Form 1 declaration (fixture).')
    for cat,service,n in a['category_service']:e.set_category(cat,service,n,'Independent synthetic Form 1 declaration (fixture).')
    for k in FACTS:e.set_fact(k,'Applicable','Synthetic fixture confirmation; not real professional evidence.')
    e.age='>3 FY';e.full_review=True;e.s.log('Supplied fictional evidence applied')
