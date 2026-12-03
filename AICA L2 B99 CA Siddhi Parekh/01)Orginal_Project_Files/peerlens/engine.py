"""Stage 3 session engine. Drafts are not regulatory certification."""
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib, hmac, secrets, random, re, json
from pathlib import Path
from .intake import *

FACTS={'R02':'Highest statutory turnover (comparable basis / ties)', 'R03':'Complete listed / PSU / central cooperative statutory population', 'R04':'Bank and insurance CSA / SBA applicability', 'R05':'Complete assurance types and tender flags', 'R06':'All >=15% revenue concentration clients', 'R07':'Signing locations and branch listed clients', 'R10':'FRRB / regulator advisory clients', 'PORTAL':'Mandatory portal selections', 'R11':'Firm age, revenue basis and period confirmed'}
STAT={'Statutory Audit','Statutory Bank Branch Audit','Central Statutory Audit - Bank','Central Statutory Audit - Insurance'}
SPECIAL={'listed','central psu','state psu','central cooperative society'}

def band(avg):
    return next((n for upper,n in [(5,10),(10,15),(20,20),(30,25),(50,30)] if avg<upper),50)

def group(r):return (r['token'],r['service'])

def truth(x):return norm(x) in {'yes','y','true','1'}

class Engine:
    def __init__(self,store):
        self.s=store;self.secret=secrets.token_bytes(32);self.rows=[];self.files=set();self.mappings=[];self.facts={k:('Information Pending','') for k in FACTS};self.declared={};self.form1={};self.nil={};self.selected={};self.approved=False;self.seed=42;self.patterns=list(PATTERNS);self.rep='';self.min_note='';self.age='Unconfirmed';self.full_review=False;self.history=[]
    def touch(self,event):
        if self.selected:self.history.append(('invalidated',tuple(sorted(self.selected)),event))
        self.selected={};self.approved=False;self.rep='';self.s.log(event)
    def token(self,value):return hmac.new(self.secret,value.upper().encode(),'sha256').hexdigest()[:24]
    def partial_intake(self):
        return bool(getattr(self,"focused",False) and self.s.project()["mode"]=="professional" and self.s.project()["reviewer_id"]=="Local Reviewer")
    def import_sheet(self,source,digest,sheet,rows,header,mapping,partner='',year='',branch='',scope=None):
        if scope is None and (digest,sheet) in self.files:return 0
        if scope is not None and not self.partial_intake():raise ValueError('Scoped import is available in the single-reviewer workspace only.')
        if scope is not None and scope[0] not in {p['id'] for p in self.s.partners()}:raise ValueError('Select an existing signing partner.')
        self.last_scope_skipped=0
        partial=self.partial_intake()
        if 'udin' not in mapping or (not partial and 'description' not in mapping):raise ValueError('Map UDIN and document description before importing.' if not partial else 'Map the UDIN heading before importing.')
        if len(set(mapping.values()))!=len(mapping):raise ValueError('A column cannot map to two fields.')
        pending=[]
        pro=self.s.project()['mode']=='professional'
        def master_lookup(items,keys):
            result=defaultdict(set)
            for item in items:
                for k in keys:
                    if item[k]:result[norm(item[k])].add(item['id'])
            return {k:next(iter(v)) for k,v in result.items() if len(v)==1}
        partners=master_lookup(self.s.partners(),('id','name','membership_no'))
        branches=master_lookup(self.s.branches(),('id','name'))
        headers=rows[header]
        def financial_value(d,k,*,signed=False):
            if k not in mapping:return None
            return amount_crore(d.get(k),headers[mapping[k]],signed=signed)
        for i,raw in enumerate(rows[header+1:],header+2):
            if not any(has_data(v) for v in raw):continue
            d={k:(raw[j] if j<len(raw) else '') for k,j in mapping.items()}
            if 'serial' in mapping and not any(has_data(v) for k,v in d.items() if k!='serial') and not any(has_data(v) for j,v in enumerate(raw) if j!=mapping['serial']):continue
            notes=[]
            if partial:
                for k,v in list(d.items()):
                    if isinstance(v,SavedCell):
                        notes.append(f'{k}: {v.note}');d[k]=v.value
                    elif isinstance(v,str) and v.lstrip().startswith('='):
                        notes.append(f'{k}: formula text without a saved value; left blank');d[k]=None
            # Explicit demo identifier gate. This does not prove that all other cells are synthetic.
            u=txt(d.get('udin')); pan=txt(d.get('pan'))
            if pro:
                from .professional import valid_udin,valid_identifier
                u=u.upper();pan=pan.upper()
                if not valid_udin(u) or (pan and not valid_identifier(pan)):
                    if not partial:raise ValueError('Invalid UDIN/PAN format or non-professional identifier. Check the mapped columns; no portal verification is performed.')
                    if not valid_udin(u):notes.append('UDIN missing or invalid format; confirm before selection')
                    if pan and not valid_identifier(pan):notes.append('Invalid client identifier; not retained, verify client identity');pan=''
            elif not re.fullmatch(r'DEMO-UDIN-[A-Za-z0-9_-]+',u) or (pan and not re.fullmatch(r'DEMO-(?:PAN|CLIENT)-[A-Za-z0-9_-]+',pan)):
                raise ValueError('Demo-only identifier required (DEMO-UDIN-… and DEMO-PAN-… or blank). No live files or mixed files allowed.')
            if not partial and any(isinstance(v,SavedCell) or (isinstance(v,str) and v.startswith('=')) for v in d.values()):raise ValueError('Formula in mapped data. Supply verified literal values in an authorised local copy.')
            source_partner=txt(d.get('partner'));source_branch=txt(d.get('branch'))
            pid=partners.get(norm(source_partner or partner),''); bid=branches.get(norm(source_branch or branch),'')
            if partial:
                for k in ('turnover','borrowing','networth'):
                    if k in mapping and txt(d.get(k)) and financial_value(d,k,signed=k=='networth') is None:notes.append(f'{k}: invalid financial value; left unknown')
                if not pid and source_partner:notes.append('Signing partner not matched to master')
                if not bid and source_branch:notes.append('Signing office not matched to master')
            signed=parse_date(d.get('signed')); generated=parse_date(d.get('generated'));desc=txt(d.get('description'))
            status=norm(d.get('status',''));status={'active':'active','valid':'active','generated':'active','revoked':'revoked','cancelled':'revoked','canceled':'revoked'}.get(status,'unknown')
            ident=pan.upper(); rowid=f'{digest[:16]}:{sheet}:{i}'
            pending.append(dict(id=rowid,source=Path(source).name,hash=digest,sheet=sheet,row=i,udin=u,client=txt(d.get('client')),token=self.token(ident) if ident else '',mask=('******'+ident[-4:] if pro else ident[:9]+'…'+ident[-2:]) if ident else '',partner=pid,branch=bid,signed=signed,generated=generated,year=fy_of(signed),file_year=year,fy=txt(d.get('fy')),description=desc,service=classify(desc,self.patterns),status=status,replacement=txt(d.get('replacement')),engagement=txt(d.get('engagement')),category=txt(d.get('category')).upper(),entity=norm(d.get('entity','')),serial=txt(d.get('serial')),turnover=financial_value(d,'turnover'),borrowing=financial_value(d,'borrowing'),networth=financial_value(d,'networth',signed=True),concentration=number(d.get('concentration')),tender=txt(d.get('tender')),advisory=txt(d.get('advisory')),portal=txt(d.get('portal')),resolution='',excluded=False,confirmed_revoked=False,highest=False,**(dict(intake_notes=notes,source_partner=source_partner,source_branch=source_branch) if partial else {})))
        if scope is not None:
            pid,fy=scope;existing={r['id'] for r in self.rows};total=len(pending)
            pending=[r for r in pending if r['partner']==pid and (fy is None or r['year']==fy) and r['id'] not in existing]
            self.last_scope_skipped=total-len(pending)
            if not pending:return 0
        self.rows.extend(pending);self.facts={k:('Information Pending','') for k in FACTS};self.declared.clear();self.form1.clear()
        if partial:
            for r in pending:self.nil.pop((r['partner'],r['year']),None)
        else:self.nil.clear()
        self.files.add((digest,sheet));self.mappings.append((Path(source).name,sheet,header+1,', '.join(f'{k} → {v+1}' for k,v in mapping.items()),len(pending)));self.touch('Local UDIN sheet imported');return len(pending)
    def match_partner(self,value):
        return next((p['id'] for p in self.s.partners() if value.casefold() in {str(p[k]).casefold() for k in ('id','name','membership_no')}),'')
    def match_branch(self,value):return next((b['id'] for b in self.s.branches() if value.casefold() in {b['id'].casefold(),b['name'].casefold()}),'')
    def issues(self):
        out={}; seen={}; tokens=defaultdict(set); ids=defaultdict(list)
        for r in self.rows:
            if r['token'] and r['client']:tokens[r['token']].add(norm(r['client']))
            if r['udin']:ids[r['udin']].append(r)
        p=self.s.project();partners={x['id']:x for x in self.s.partners()};branches={x['id']:x for x in self.s.branches()}
        partial=self.partial_intake()
        for r in self.rows:
            problems=[]; u=r['udin']
            if r['excluded']:
                if r['status']=='revoked' and r['replacement'] and any(x['udin']==r['replacement'] and x['status']=='active' and not x['excluded'] and x['token']==r['token'] and x['engagement']==r['engagement'] and x['service']==r['service'] and x['partner']==r['partner'] and x['branch']==r['branch'] and x['signed']==r['signed'] for x in self.rows):out[r['id']]=['Resolved replacement'];continue
                if r['resolution'] and r['status']!='revoked':out[r['id']]=['Excluded by reviewer: '+r['resolution']];continue
            valid=True
            if partial:
                from .professional import valid_udin
                valid=valid_udin(u)
                if not valid:problems.append('Missing/invalid UDIN; confirm number')
            if valid and u in seen:
                prev=seen[u]; keys=('token','client','partner','branch','signed','fy','service','status','engagement','category','entity','turnover','concentration','tender','advisory','portal','replacement')
                if all(prev.get(k)==r.get(k) for k in (*keys,'borrowing','networth')):out[r['id']]=['Exact duplicate'];continue
                problems.append('Conflicting duplicate UDIN')
            elif valid:seen[u]=r
            if not r['signed']:problems.append('Missing/invalid signing date')
            elif not p['review_start']<=r['signed']<=p['review_end']:out[r['id']]=['Outside signing period'];continue
            if r['file_year'] and r['year']!=r['file_year']:problems.append('File year differs from signing year')
            if r['service']=='Non-assurance':out[r['id']]=['Non-assurance'];continue
            if r['service']=='Unclassified':problems.append('Confirm service')
            if r['status']!='active' and not (r['status']=='revoked' and r['confirmed_revoked'] and r['resolution']):problems.append('Confirm revoked/unknown UDIN and underlying engagement')
            if not r['token']:problems.append('Missing reliable client identifier')
            elif len(tokens[r['token']])>1:problems.append('Conflicting names for client token')
            if r['partner'] not in partners:problems.append('Confirm signing partner')
            elif r['signed'] and ((partners[r['partner']]['joined_on'] or '0000')>r['signed'] or (partners[r['partner']]['left_on'] or '9999')<r['signed'] or partners[r['partner']]['assurance_status']=='no'):problems.append('Partner outside applicable dates/status')
            if r['branch'] not in branches:problems.append('Confirm signing location')
            elif branches[r['branch']]['assurance_status']=='no':problems.append('Location not marked assurance')
            if not r['engagement']:problems.append('Confirm distinct engagement reference')
            if not re.fullmatch(r'[A-K]',r['category']):problems.append('Confirm Form 1 A–K category')
            if not r['fy']:problems.append('Confirm underlying engagement period')
            if problems:out[r['id']]=problems
        # A conflict makes all affected UDIN rows ineligible until resolved.
        for u,rs in ids.items():
            if any('Conflicting duplicate UDIN' in out.get(r['id'],[]) for r in rs):
                for r in rs:
                    if not r['excluded']:out[r['id']]=['Conflicting duplicate UDIN']
        return out
    def eligible(self):
        issues=self.issues(); result=[];seen=set()
        for r in self.rows:
            if r['id'] in issues:continue
            key=(r['token'],r['service'],r['partner'],r['branch'],r['signed'],r['fy'],r['engagement'])
            if key in seen:continue
            seen.add(key);result.append(r)
        return result
    def unresolved(self):
        harmless=('Exact duplicate','Non-assurance','Outside signing period','Resolved replacement','Excluded by reviewer:')
        return {k:v for k,v in self.issues().items() if not all(any(x.startswith(a) for a in harmless) for x in v)}
    def counts(self):
        e=self.eligible();return dict(raw=len(self.rows),unique=len({r['udin'] for r in self.rows if r['udin']}),clients=len({r['token'] for r in e}),engagements=len(e),groups=len({group(r) for r in e}),exceptions=len(self.unresolved()))
    def correction(self,id,changes,reason):
        if not reason.strip():raise ValueError('Record evidence / justification.')
        r=next(x for x in self.rows if x['id']==id);new=r.copy()
        for k,v in changes.items():
            if k=='udin' and self.partial_intake():
                from .professional import valid_udin
                value=txt(v).upper()
                if value!=r['udin'] and not valid_udin(value):raise ValueError('Enter a valid-format UDIN to correct this field.')
                new['udin']=value
            elif k in ('partner','branch','service','status','category','engagement','fy','file_year','client','entity','tender','advisory','portal','replacement'):new[k]=v
            elif k=='signed':new[k]=parse_date(v);new['year']=fy_of(new[k])
            elif k in ('turnover','concentration'):new[k]=number(v)
            elif k=='identifier' and v:
                if self.s.project()['mode']=='professional':
                    from .professional import valid_identifier
                    if not valid_identifier(v):raise ValueError('Enter PAN or CLIENT- reference in valid format.')
                    new['mask']='******'+v[-4:]
                else:
                    if not re.fullmatch(r'DEMO-(?:PAN|CLIENT)-[A-Za-z0-9_-]+',v):raise ValueError('Use a synthetic identifier.')
                    new['mask']=v[:9]+'…'+v[-2:]
                new['token']=self.token(v)
            elif k in ('excluded','confirmed_revoked','highest'):new[k]=bool(v)
        new['resolution']=reason; self.history.append(('correction',id,r.copy(),new.copy(),reason)); r.update(new);self.facts={k:('Information Pending','') for k in FACTS};self.touch('Reviewer corrected source record')
    def set_fact(self,k,status,evidence):
        if k not in FACTS or status not in ('Applicable','Not Applicable','Information Pending'):raise ValueError('Invalid fact.')
        if status!='Information Pending' and not evidence.strip():raise ValueError('Evidence required for confirmation.')
        self.facts[k]=(status,evidence);self.touch('Mandatory information updated '+k)
    def set_recon(self,partner,year,count,reason):
        if not reason.strip() or int(count)<0:raise ValueError('Enter a nonnegative declared count and source / reason.')
        self.declared[(partner,year)]=(int(count),reason);self.touch('Form 1 partner-year reconciliation updated')
    def set_nil(self,partner,year,reason):
        if not reason.strip():raise ValueError('NIL requires evidence.')
        if any(r['partner']==partner and r['year']==year for r in self.rows):raise ValueError('Records exist for this group; reconcile rather than declaring NIL.')
        self.nil[(partner,year)]=reason;self.set_recon(partner,year,0,reason)
    def expected(self):return [(p['id'],v['fy']) for p,vals in self.s.matrix() for v in vals if v['expected']]
    def reconciliation(self):
        c=Counter((r['partner'],r['year']) for r in self.eligible());return [(p,y,c[p,y],self.declared.get((p,y),(None,''))[0], 'Matched' if (p,y) in self.declared and self.declared[p,y][0]==c[p,y] and (c[p,y]>0 or (p,y) in self.nil) else 'Pending / difference') for p,y in self.expected()]
    def set_category(self,cat,service,count,reason):
        if not re.fullmatch('[A-K]',cat) or service not in SERVICES[:-2] or int(count)<0 or not reason.strip():raise ValueError('Valid category, service, count and evidence required.')
        self.form1[(cat,service)]=(int(count),reason);self.touch('Form 1 category/service reconciliation updated')
    def category_recon(self):
        c=Counter((r['category'],r['service']) for r in self.eligible());return [(k[0],k[1],c[k],self.form1.get(k,(None,''))[0], 'Matched' if k in self.form1 and self.form1[k][0]==c[k] else 'Pending / difference') for k in sorted(set(c)|set(self.form1))]
    def minimum(self,e):
        n=len({group(r) for r in e});clients=len({r['token'] for r in e});f=self.s.finance(); vals=[x['revenue_from_assurance_clients'] for x in f]
        if not vals or any(x is None for x in vals) or not n or self.age=='Unconfirmed' or self.s.project()['cycle']=='New Unit / special case':return None,False,'Confirm revenue, age and scope; New Unit requires separate procedure.'
        avg=Decimal(sum(vals))/len(vals)/1_000_000_000; target=band(avg)
        if self.age=='1–3 FY' and clients<10:return n,True,f'100% population; Board intimation; {18 if clients<5 else 36}-month guidance.'
        if n<target:return n,True,'100% population; Board intimation; '+('18-month guidance.' if self.age=='>3 FY' else 'Young firm exception requires Board clarification.')
        return target,False,f'Average revenue ₹{avg:.4f} crore; revenue-band minimum {target}.'
    def constraints(self,e):
        req=[]; byid={r['id']:r for r in e}
        def add(rule,reason,rs,count=1,groups=False):req.append((rule,reason,{r['id'] for r in rs},count,groups))
        statutory=[r for r in e if r['service'] in STAT]
        nums=[r['turnover'] for r in statutory if r['turnover'] is not None]
        overrides=[r for r in statutory if r['highest']]
        if overrides:
            for g in sorted({group(r) for r in overrides},key=lambda g:min(r['id'] for r in overrides if group(r)==g)):add('R02','Reviewer-confirmed highest statutory turnover',[r for r in overrides if group(r)==g])
        elif nums:
            # Conservative tie treatment: one assignment for each tied distinct client/service group.
            maximum=max(nums);top=[r for r in statutory if r['turnover']==maximum]
            for g in sorted({group(r) for r in top},key=lambda g:min(r['id'] for r in top if group(r)==g)):add('R02','Highest statutory turnover (including ties)',[r for r in top if group(r)==g])
        special=[r for r in statutory if r['entity'] in SPECIAL];n=len({group(r) for r in special})
        if 0<n<5:
            for r in special:add('R03','All special-category instances (population below five groups)',[r])
        elif n:add('R03','Special statutory category',special,5,True)
        for typ in ('Central Statutory Audit - Bank','Central Statutory Audit - Insurance'):
            rs=[r for r in e if r['service']==typ]
            if rs:add('R04',typ,rs)
        if not any(r['service'].startswith('Central Statutory') for r in e):
            rs=[r for r in e if r['service']=='Statutory Bank Branch Audit']
            if rs:add('R04','SBA substitution',rs)
        for typ in sorted({r['service'] for r in e}):add('R05','Service: '+typ,[r for r in e if r['service']==typ])
        # Conservative demo interpretation: each tender, concentration/advisory client, branch-listed client and portal-marked instance.
        for r in e:
            if truth(r['tender']):add('R05','Tender assignment',[r])
            if truth(r['portal']):add('PORTAL','Portal mandatory instance',[r])
        for rule,reason,rs in [('R06','Revenue concentration >=15%',[r for r in e if r['concentration'] is not None and r['concentration']>=15]),('R10','Regulatory advisory',[r for r in e if truth(r['advisory'])])]:
            for token in sorted({r['token'] for r in rs},key=lambda t:min(r['id'] for r in rs if r['token']==t)):add(rule,reason,[r for r in rs if r['token']==token])
        for b in self.s.branches():
            rs=[r for r in e if r['branch']==b['id']]
            if rs or b['assurance_status']=='yes':add('R07','Location: '+b['id'],rs)
            if not b['is_ho']:
                listed=[r for r in rs if r['entity']=='listed']
                for token in sorted({r['token'] for r in listed},key=lambda t:min(r['id'] for r in listed if r['token']==t)):add('R07','Branch listed client',[r for r in listed if r['token']==token])
        for p in self.s.partners():
            rs=[r for r in e if r['partner']==p['id']];expected=[(a,y) for a,y in self.expected() if a==p['id']]
            if rs or (expected and not all(k in self.nil for k in expected)):add('R08','Partner: '+p['id'],rs)
        for y in self.s.years():add('R09','Signing FY: '+y['fy'],[r for r in e if r['year']==y['fy']])
        return req
    def generate(self,seed=42):
        e=self.eligible();byid={r['id']:r for r in e};target,full,note=self.minimum(e);req=self.constraints(e);rng=random.Random(seed);order=sorted(byid);rng.shuffle(order);rank={k:i for i,k in enumerate(order)};self.selected={};self.approved=False;self.rep='';self.seed=seed;self.min_note=note
        if full:self.selected={k:['R11 Full population'] for k in order}
        for rule,why,ids,n,distinct in req:
            while True:
                existing=set(self.selected)&ids;covered={group(byid[k]) for k in existing};count=len(covered) if distinct else len(existing)
                if count>=n:break
                candidates=[k for k in ids if k not in self.selected and (not distinct or group(byid[k]) not in covered)]
                if not candidates:break
                # Prefer covering other constraints, then deterministic seeded order.
                k=min(candidates,key=lambda k:(-sum(k in q[2] and not (set(self.selected)&q[2]) for q in req),rank[k]));self.selected[k]=[]
            for k in set(self.selected)&ids:self.selected[k].append(rule+' '+why)
        if target is not None:
            for k in order:
                if len({group(byid[x]) for x in self.selected})>=target:break
                if group(byid[k]) not in {group(byid[x]) for x in self.selected}:self.selected[k]=['R11 Seeded additional selection']
        self.s.log('Draft sample selection generated');self.history.append((seed,tuple(sorted(self.selected))));return self.results()
    def results(self):
        e=self.eligible();byid={r['id']:r for r in e};sel=set(self.selected)&set(byid);out=[]
        for rule,why,ids,n,distinct in self.constraints(e):
            got=len({group(byid[k]) for k in sel&ids}) if distinct else len(sel&ids);out.append((rule,why,'Met' if got>=n else 'Unmet',f'{got}/{n}'))
        for k,(status,evidence) in self.facts.items():
            # N/A cannot suppress contradictory flags or criteria; required evidence is always pending without confirmation.
            relevant=any(r[0]==k and not r[2]==set() for r in self.constraints(e))
            bad=status=='Information Pending' or (status=='Not Applicable' and relevant) or (k in {'R05','R07','R11'} and status!='Applicable') or (status=='Applicable' and k in {'R02','R03','R04','R06','R10','PORTAL'} and not relevant)
            out.append((k,FACTS[k],'Pending' if bad else 'Confirmed (demo)',status))
        statutory=[r for r in e if r['service'] in STAT]
        # Full-population fact confirmations may come from Form 1 or a separately verified declaration;
        # absence of a per-row field alone never establishes non-applicability.
        overrides=[r for r in statutory if r['highest']]
        if statutory and self.facts['R02'][0]!='Applicable':out.append(('R02','Statutory audit population exists','Pending','Confirm applicability'))
        if statutory and not overrides and any(r['turnover'] is None for r in statutory):out.append(('R02','Comparable turnover missing','Pending','Enter comparable figures or identify verified highest assignment with evidence'))
        if overrides:
            known=[r['turnover'] for r in statutory if r['turnover'] is not None]; marked=[r['turnover'] for r in overrides if r['turnover'] is not None]
            if known and marked and max(known)>max(marked):out.append(('R02','Highest designation contradicts known turnover','Pending','Resolve turnover evidence'))
        if any(r['service'].startswith('Central Statutory') for r in e) and any(r['service']=='Statutory Bank Branch Audit' for r in e):out.append(('R04','Mixed CSA/SBA interpretation','Pending','Professional clarification required'))
        target,full,note=self.minimum(e);n=len({group(byid[k]) for k in sel});out.append(('R11','Minimum sample groups','Met' if target is not None and n>=target and (not full or sel==set(byid)) else 'Pending',f'{n} / {target if target is not None else "unconfirmed"}; {note}'))
        if full and self.age=='1–3 FY' and len({r['token'] for r in e})>=10:out.append(('R11','Young firm insufficient population','Pending','Board clarification required'))
        out.append(('R12','Countable sample groups','Met' if not (set(self.selected)-set(byid)) else 'Unmet',f'{n} groups; {len(sel)} instances'))
        out.append(('R01','Representative rationale','Confirmed (demo)' if self.rep else 'Pending',self.rep or 'Reviewer rationale needed'))
        recon=self.reconciliation()+self.category_recon();out.append(('DATA','Form 1 reconciliation','Met' if recon and all(r[-1]=='Matched' for r in recon) else 'Pending','Partner/year and A–K service counts'))
        if any(r['assurance_status']=='unknown' for r in self.s.partners()+self.s.branches()):out.append(('DATA','Unknown assurance status in masters','Pending','Confirm partner / branch status'))
        out.append(('DATA','Unresolved records','Pending' if self.unresolved() else 'Met',str(len(self.unresolved()))))
        p=self.s.project();years=self.s.years(); ordinary=bool(years) and len(years)==3 and p['review_start']==years[0]['start_date'] and p['review_end']==years[-1]['end_date'] and p['scope']=='HO and branches' and p['cycle']!='New Unit / special case'
        out.append(('DATA','Scope confirmation','Confirmed (demo)' if self.full_review and ordinary else 'Pending','Full ordinary three-year review scope only; short/special cases require clarification'))
        return out
    def modify(self,add=None,remove=None,reason=''):
        if not reason.strip():raise ValueError('Enter a justification.')
        ids={r['id'] for r in self.eligible()};before=dict(self.selected)
        if add:
            if add not in ids:raise ValueError('Only eligible engagements can be added.')
            self.selected[add]=['Reviewer: '+reason]
        if remove:self.selected.pop(remove,None)
        self.approved=False;self.rep='';self.s.log('Draft sample modified');self.history.append(('modified',tuple(sorted(before)),tuple(sorted(self.selected)),reason));return self.results()
    def approve(self,reason):
        if not reason.strip():raise ValueError('Reviewer rationale required.')
        self.rep=reason
        if not self.selected or any(x[2] in ('Pending','Unmet') for x in self.results()):self.approved=False;raise ValueError('Unresolved criteria remain. Draft cannot be approved.')
        self.approved=True;self.s.log('Demo selection approved (not professional clearance)')
