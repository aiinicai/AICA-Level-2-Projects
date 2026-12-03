"""V1.3.6 single-reviewer rules: ICAI supplied PDF pp.3–5 + reviewer workbook.
No Form 1 ingestion. Optional evidence is explicit, not inferred from silence.
"""
from collections import Counter, defaultdict
from decimal import Decimal
import random
from .engine import Engine, STAT, SPECIAL, group, truth

REVISION='ICAI-10-2026-12-02'
RULES=[('R01','Representative assurance population','Proportion-aware seeded fill; reviewer confirms representativeness.'),('R02','Highest statutory audit turnover','Highest known statutory assignment across all partners; ties retained. Verify comparable turnover and missing amounts.'),('R03','Listed / PSU / central cooperative statutory audits','At least five distinct client/service samples collectively; all instances if fewer than five groups.'),('R04','Bank and insurance CSA / SBA','One bank CSA and one insurance CSA where present; SBA substitution when no CSA. Mixed cases require confirmation.'),('R05','Each assurance service type and tender','Cover every actual type, including trust, RERA and forensic; tender assignments flagged separately.'),('R06','Revenue concentration >=15%','Each identified qualifying client; firm revenue share, not client turnover.'),('R07','Every assurance location; branch listed clients','Cover each location and each identified listed client at each branch.'),('R08','Every assurance partner','Add a sample only if not already covered.'),('R09','Every year under review','Cover actual signing years; same client/service across years counts once.'),('R10','FRRB / regulator advisories','Each identified affected assurance client is mandatory.')]
FACT_RULES={'R02','R03','R04','R05','R06','R07','R10'}
EXTRA_TYPES=['RERA Audit','Forensic Audit','VAT Audit']
EXTRA_PATTERNS=[('RERA Audit',r'\brera audit\b|\breal estate regulatory authority audit\b'),('Forensic Audit',r'\bforensic audit\b'),('VAT Audit',r'\bvat audit\b')]

def constraints(engine,e):
    req=[q for q in Engine.constraints(engine,e) if q[0] not in ('R02','PORTAL')]
    def tops(rule,reason,rs):
        known=[r for r in rs if r['turnover'] is not None]
        maximum=max((x['turnover'] for x in known),default=None)
        top=[r for r in known if r['turnover']==maximum]
        # An explicit reviewer designation is additional evidence, never a way to displace the known maximum.
        if rule=='R02':top+= [r for r in rs if r.get('highest') and r not in top]
        for g in sorted({group(r) for r in top}):
            req.insert(0,(rule,reason,{r['id'] for r in top if group(r)==g},1,False))
    tops('R02X','Reviewer policy: highest known turnover across statutory and tax audits',[r for r in e if r['service'] in STAT|{'Tax Audit'}])
    tops('R02','ICAI: highest known statutory audit turnover',[r for r in e if r['service'] in STAT])
    # Human-readable coverage reasons instead of internal master IDs.
    ps={p['id']:p['name'] for p in engine.s.partners()};bs={b['id']:b['name'] for b in engine.s.branches()}
    req=[(rule,('Partner: '+ps.get(why[9:],why[9:]) if rule=='R08' and why.startswith('Partner: ') else 'Location: '+bs.get(why[10:],why[10:]) if rule=='R07' and why.startswith('Location: ') else why),ids,n,distinct) for rule,why,ids,n,distinct in req]
    # Keep identified portal instructions if already supplied, even though not an ICAI page-4 rule.
    for r in e:
        if truth(r.get('portal','')):req.append(('PORTAL','Reviewer-identified portal instruction',{r['id']},1,False))
    return req

def count(q,selected,byid):
    found=selected&q[2]
    return len({group(byid[k]) for k in found}) if q[4] else len(found)

def reasons(engine,e=None):
    e=engine.eligible() if e is None else e;byid={r['id']:r for r in e};selected=set(engine.selected)&set(byid)
    req=constraints(engine,e)
    for k in selected:
        old=[v for v in engine.selected[k] if v.startswith(('Reviewer:','R11 ','R01 '))]
        engine.selected[k]=list(dict.fromkeys(old+[q[0]+' '+q[1] for q in req if k in q[2]])) or ['R01 Representative additional selection']

def generate(engine,e,seed,target,full):
    byid={r['id']:r for r in e};req=constraints(engine,e);order=sorted(byid);random.Random(seed).shuffle(order);rank={k:i for i,k in enumerate(order)}
    sel=set(order) if full else set();selected_groups={group(byid[k]) for k in sel}
    # Hard obligations before any discretionary fill. A selected instance can satisfy several rules.
    for q in req:
        while count(q,sel,byid)<q[3]:
            covered={group(byid[k]) for k in sel&q[2]}
            candidates=q[2]-sel
            if q[4]:candidates={k for k in candidates if group(byid[k]) not in covered}
            if not candidates:break
            pending=[p for p in req if count(p,sel,byid)<p[3]]
            k=min(candidates,key=lambda k:(-sum(k in p[2] and (not p[4] or group(byid[k]) not in {group(byid[j]) for j in sel&p[2]}) for p in pending),group(byid[k]) not in selected_groups,rank[k]))
            sel.add(k);selected_groups.add(group(byid[k]))
    # Service-stratified fill by greatest proportional shortfall; stable seeded tie-break.
    population=Counter(g[1] for g in {group(r) for r in e});current=Counter(g[1] for g in selected_groups);pool=defaultdict(list)
    for k in order:pool[byid[k]['service']].append(k)
    pointers=Counter();total=sum(population.values());fill=set()
    while len(selected_groups)<target:
        choices=[]
        for t,ks in pool.items():
            while pointers[t]<len(ks) and group(byid[ks[pointers[t]]]) in selected_groups:pointers[t]+=1
            if pointers[t]<len(ks):choices.append(t)
        if not choices:break
        t=min(choices,key=lambda t:(-(Decimal(target)*population[t]/total-current[t]),rank[pool[t][pointers[t]]],t))
        k=pool[t][pointers[t]];sel.add(k);fill.add(k);selected_groups.add(group(byid[k]));current[t]+=1
    engine.selected={k:(['R11 Full eligible population'] if full else ['R01 Seeded proportion-aware selection'] if k in fill else []) for k in order if k in sel}
    reasons(engine,e)

def fact_results(engine,e):
    out=[];req=constraints(engine,e);stat=[r for r in e if r['service'] in STAT];combined=[r for r in e if r['service'] in STAT|{'Tax Audit'}]
    # Separate observed coverage from completeness of evidence. All missing facts are explicit.
    positive={'R02':bool(stat),'R03':any(r['entity'] in SPECIAL and r['service'] in STAT for r in e),'R04':any(r['service'].startswith('Central Statutory') or r['service']=='Statutory Bank Branch Audit' for r in e),'R05':any(truth(r['tender']) for r in e),'R06':any(r['concentration'] is not None and r['concentration']>=15 for r in e),'R07':any(r['entity']=='listed' and any(b['id']==r['branch'] and not b['is_ho'] for b in engine.s.branches()) for r in e),'R10':any(truth(r['advisory']) for r in e)}
    for rule,title,_ in RULES:
        if rule not in FACT_RULES:continue
        state,note=engine.facts.get(rule,('Information Pending',''))
        if state=='Information Pending':out.append((rule,title+' — evidence completeness','Not assessed','Confirm applicability and evidence on ICAI Selection Criteria; observed coverage alone is not proof.'))
        elif state=='Not Applicable':out.append((rule,title+' — applicability','Pending' if positive[rule] else 'Not applicable (reviewer confirmed)',('Contradicts known records. ' if positive[rule] else '')+note))
        else:
            # R05/R07 have universal coverage; completeness confirmation may establish no tender/listed branch clients.
            has=positive[rule] or rule in ('R05','R07')
            if rule=='R02':has=bool(stat) and (all(r['turnover'] is not None for r in stat) or any(r.get('highest') for r in stat))
            out.append((rule,title+' — evidence completeness','Confirmed by reviewer' if has else 'Pending',note if has else 'Applicable but no matching eligible records marked. '+note))
    for rule,title,rs in [('R02','Statutory turnover completeness',stat),('R02X','Combined statutory / tax turnover completeness',combined)]:
        missing=sum(r['turnover'] is None for r in rs)
        if missing:out.append((rule,title,'Not assessed',f'{missing} of {len(rs)} eligible instances lack turnover. Known maximum selected; actual maximum not established.'))
        if not rs:out.append((rule,title,'Not assessed','No eligible matching service population; confirm applicability.'))
    known=[r['turnover'] for r in stat if r['turnover'] is not None]
    if known and any(r.get('highest') and r['turnover'] is not None and r['turnover']<max(known) for r in stat):out.append(('R02','Highest turnover designation conflict','Pending','Reviewer flag contradicts a higher known statutory turnover. Correct the data.'))
    if any(r['service'].startswith('Central Statutory') for r in e) and any(r['service']=='Statutory Bank Branch Audit' for r in e):out.append(('R04','Mixed CSA / SBA applicability','Not assessed','PDF substitution applies when PU does not undertake CSA; verify mixed cases independently.'))
    # Known mandatory facts on ineligible records must not disappear.
    ids={r['id'] for r in e};unresolved=engine.unresolved()
    for rule,check in [('R03',lambda r:r['entity'] in SPECIAL and r['service'] in STAT),('R05',lambda r:truth(r['tender'])),('R06',lambda r:r['concentration'] is not None and r['concentration']>=15),('R07',lambda r:r['entity']=='listed'),('R10',lambda r:truth(r['advisory']))]:
        n=sum(r['id'] in unresolved and r['id'] not in ids and check(r) for r in engine.rows)
        if n:out.append((rule,'Known flagged records not yet eligible','Pending',f'{n} flagged source rows require resolution.'))
    return out
