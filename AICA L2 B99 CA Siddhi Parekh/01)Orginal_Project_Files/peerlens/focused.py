"""Selection-only workspace. Missing regulatory facts are not declared compliant."""
from collections import Counter, defaultdict
from decimal import Decimal
import random
from .engine import Engine, group, band, STAT, SPECIAL, truth
from .intake import norm, number
from . import revised_selection as revised

class FocusedEngine(Engine):
    focused=True
    def __init__(self,store):
        super().__init__(store);self.requested=0;self.selection_rule_revision=revised.REVISION
    def _mapping_keys(self):
        # Old snapshots only stored the display mapping, not its digest. Recover
        # the association in original insertion order from retained source rows.
        if len(getattr(self,'mapping_keys',[]))==len(self.mappings):return self.mapping_keys if hasattr(self,'mapping_keys') else []
        by=defaultdict(list)
        for r in self.rows:
            key=(r['hash'],r['sheet']);name=(r['source'],r['sheet'])
            if key not in by[name]:by[name].append(key)
        keys=[]
        for source,sheet,_,_,count in self.mappings:
            matches=by[source,sheet];keys.append(matches.pop(0) if count and matches else None)
        self.mapping_keys=keys
        return keys
    def import_sheet(self,*args,**kw):
        self.last_scope_skipped=0
        source,digest,sheet=args[:3] if len(args)>=3 else (kw['source'],kw['digest'],kw['sheet'])
        keys=list(self._mapping_keys());key=(digest,sheet);old=len(self.mappings)
        scope=kw.get('scope')
        if scope is not None and key in keys:
            header=args[4] if len(args)>4 else kw['header'];mapping=args[5] if len(args)>5 else kw['mapping']
            prior=self.mappings[keys.index(key)]
            if prior[2]!=header+1 or prior[3]!=', '.join(f'{k} → {v+1}' for k,v in mapping.items()):
                # Order of dict keys is immaterial; compare the actual bindings.
                if prior[2]!=header+1 or set(prior[3].split(', '))!={f'{k} → {v+1}' for k,v in mapping.items()}:raise ValueError('This worksheet has retained rows with a different mapping. Remove the full source worksheet before remapping it.')
        start=len(self.rows);n=super().import_sheet(*args,**kw)
        if len(self.mappings)>old:
            if key in keys:
                i=keys.index(key);m=self.mappings[i];self.mappings[i]=(*m[:4],m[4]+n);self.mappings.pop()
            else:keys.append(key)
        self.mapping_keys=keys
        for r in self.rows[start:]:
            if not r['token'] and norm(r['client']):
                r['token']=self.token('NAME-ONLY:'+norm(r['client']));r['mask']='Name-only (provisional)'
        return n
    def scope_rows(self,partner,year=None):
        if partner not in {p['id'] for p in self.s.partners()}:raise ValueError('Select an existing signing partner.')
        return [r for r in self.rows if r['partner']==partner and (year is None or r['year']==year)]
    def source_sets(self):
        by=defaultdict(list)
        for r in self.rows:by[r['hash'],r['sheet']].append(r)
        return [(key,rs[0]['source'],key[1],len(rs)) for key,rs in by.items()]
    def remove_scope(self,partner,year=None,reason=''):
        return self._remove_intake(self.scope_rows(partner,year),reason,'partner '+partner+' / '+('all years' if year is None else year or 'unknown signing year'))
    def remove_source(self,key,reason=''):
        key=tuple(key)
        return self._remove_intake([r for r in self.rows if (r['hash'],r['sheet'])==key],reason,'selected source worksheet')
    def _remove_intake(self,removed,reason,description):
        if not reason.strip():raise ValueError('Enter a reason for the data revision.')
        if not removed:raise ValueError('No imported rows match this selection. No data changed.')
        keys=self._mapping_keys();ids={r['id'] for r in removed};affected={(r['hash'],r['sheet']) for r in removed}
        remaining=[r for r in self.rows if r['id'] not in ids];counts=Counter((r['hash'],r['sheet']) for r in remaining)
        maps=[];newkeys=[]
        for m,key in zip(self.mappings,keys):
            if key in affected:
                if not counts[key]:continue
                m=(*m[:4],counts[key])
            maps.append(m);newkeys.append(key)
        self.rows=remaining;self.mappings=maps;self.mapping_keys=newkeys
        self.files.difference_update(key for key in affected if not counts[key])
        for r in removed:self.nil.pop((r['partner'],r['year']),None)
        self.facts={k:('Information Pending','') for k in self.facts};self.declared.clear();self.form1.clear();self.min_note=''
        self.touch(f'Intake revision: removed {len(removed)} rows from {description}; '+reason.strip()[:350])
        return len(removed)
    def correction(self,id,changes,reason):
        super().correction(id,changes,reason)
        r=next(x for x in self.rows if x['id']==id)
        if (not r['token'] or r['mask']=='Name-only (provisional)') and norm(r['client']):
            r['token']=self.token('NAME-ONLY:'+norm(r['client']));r['mask']='Name-only (provisional)'
    def issues(self):
        # Form 1 classifications and separate engagement periods/references are not required inputs.
        out=super().issues();byid={r['id']:r for r in self.rows}
        for id,problems in list(out.items()):
            r=byid[id];keep=[p for p in problems if p not in ('Confirm Form 1 A–K category','Confirm distinct engagement reference','Confirm underlying engagement period') and not (p=='Confirm revoked/unknown UDIN and underlying engagement' and r['status']=='unknown')]
            if keep:out[id]=keep
            else:del out[id]
        return out
    def eligible(self):
        issues=self.issues();result=[];seen=set()
        for r in self.rows:
            if r['id'] in issues:continue
            key=(r['token'],r['service'],r['partner'],r['branch'],r['signed'],r['fy'],r['engagement'] or r['udin'])
            if key in seen:continue
            seen.add(key);result.append(r)
        return result
    def minimum(self,e):
        n=len({group(r) for r in e}); vals=[x['revenue_from_assurance_clients'] for x in self.s.finance()]
        if not n:return None,False,'No eligible assurance population.'
        if self.partial_intake() and self.age=='1–3 FY' and len({r['token'] for r in e})<10:
            clients=len({r['token'] for r in e})
            return n,True,f'Annexure B(B): {clients} distinct assurance clients; select all available eligible instances; Board intimation required. Verify complete population.'
        if not vals or any(v is None for v in vals):return None,False,'Enter only annual assurance-client revenue, or choose a provisional sample target. Annexure B minimum not established.'
        avg=Decimal(sum(vals))/len(vals)/1_000_000_000; base=band(avg)
        note=f'Average annual assurance-client revenue INR {avg:.4f} crore; ordinary revenue-band minimum {base}. '+('Firm age confirmed: '+self.age+'; special-cycle treatment requires verification.' if self.partial_intake() and self.age!='Unconfirmed' else 'Age/special-cycle treatment not assessed.')
        if n<base:return n,True,note+' Available countable population is smaller: select all available; Board/age implications need reviewer verification.'
        return base,False,note
    def constraints(self,e):
        if self.partial_intake():return revised.constraints(self,e)
        # Legacy non-single-reviewer workflow retained.
        return [x for x in super().constraints(e) if x[0] not in ('R10','PORTAL')]
    def generate(self,seed=42,requested=None):
        e=self.eligible();n=len({group(r) for r in e});base,full,_=self.minimum(e)
        if not n:raise ValueError('Import and classify eligible UDIN records before sampling.')
        if requested is not None:
            requested=int(requested)
            if requested<0 or (requested and requested>n):raise ValueError('Requested sample count must be within the countable population.')
            if requested and base is not None and requested<base:raise ValueError(f'Requested count cannot be below the calculated minimum of {base}.')
            self.requested=requested
        # Finance/intake changes can make the former request obsolete. Never silently lower it.
        if self.requested and (self.requested>n or (base is not None and self.requested<base)):raise ValueError('Revise requested sample count for the current population/minimum.')
        if base is None and not self.requested:raise ValueError('Enter assurance-client revenue or an explicit provisional requested count.')
        if self.partial_intake():
            self.approved=False;self.rep='';self.seed=seed;self.selection_rule_revision=revised.REVISION
            self.min_note=self.minimum(e)[2];revised.generate(self,e,seed,max(base or 0,self.requested),full)
            self.s.log('Draft generated using ICAI ten-criterion rule revision');self.history.append((seed,tuple(sorted(self.selected))))
            return self.results()
        super().generate(seed)
        byid={r['id']:r for r in e};target=max(base or 0,self.requested)
        selected_groups={group(byid[k]) for k in self.selected};order=sorted(byid);random.Random(seed).shuffle(order)
        for k in order:
            if len(selected_groups)>=target:break
            if group(byid[k]) not in selected_groups:
                self.selected[k]=['Reviewer requested larger sample – seeded additional selection'];selected_groups.add(group(byid[k]))
        self.history[-1]=(seed,tuple(sorted(self.selected)));return self.results()
    def results(self):
        e=self.eligible();byid={r['id']:r for r in e};sel=set(self.selected)&set(byid);out=[]
        for rule,why,ids,n,distinct in self.constraints(e):
            got=len({group(byid[k]) for k in sel&ids}) if distinct else len(sel&ids)
            out.append((rule,why,'Met' if got>=n else 'Unmet',f'{got}/{n} (available data)'))
        groups=len({group(byid[k]) for k in sel});base,full,note=self.minimum(e)
        if base is None:out.append(('R11','Revenue-band minimum','Not assessed',note))
        else:out.append(('R11','Revenue-band minimum','Met' if groups>=base and (not full or sel==set(byid)) else 'Unmet',f'{groups}/{base}; {note}'))
        if self.partial_intake() and groups>max(base or 0,self.requested):out.append(('TARGET','Selection exceeds requested / ordinary minimum','Observed',f'{groups} selected; {max(base or 0,self.requested)} target. Mandatory coverage or reviewer additions may require more.'))
        if self.requested:out.append(('TARGET','Reviewer requested count','Met' if groups>=self.requested else 'Unmet',f'{groups}/{self.requested}'))
        out.append(('R12','Countable groups','Met' if not (set(self.selected)-set(byid)) else 'Unmet',f'{groups} groups; {len(sel)} instances'))
        out.append(('DATA','Unresolved source records','Pending' if self.unresolved() else 'Met',str(len(self.unresolved()))))
        received={(r['partner'],r['year']) for r in self.rows}
        missing=[(p,y) for p,y in self.expected() if (p,y) not in received and (p,y) not in self.nil]
        if missing:out.append(('DATA','Expected partner-year groups without source records','Pending',str(len(missing))))
        # No Form 1 entry. Unknown facts remain visible, regardless of apparent flags in supplied columns.
        for rule,what in ([] if self.partial_intake() else [('R02','Highest statutory audit turnover / comparability'),('R03','Complete listed / PSU / cooperative population'),('R04','Complete bank / insurance CSA / SBA applicability'),('R05','Complete service and tender population'),('R06','15% revenue concentration'),('R07','Complete location and branch-listed coverage'),('R10','FRRB or regulatory advisory clients'),('R11','Age, special cycles and certificate implications')]):
            out.append((rule,what,'Not assessed','No independent disclosure required by this tool; reviewer verifies externally. Available imported flags may guide selection.' if rule!='R10' else 'Outside this tool’s selection scope; reviewer verifies separately.'))
        if self.partial_intake():
            out.extend(revised.fact_results(self,e))
            out.append(('R11','Age, special cycles and certificate implications','Not assessed',('Firm age category confirmed: '+self.age+'. ' if self.age!='Unconfirmed' else 'Firm age not confirmed. ')+'Verify special-cycle and Board implications separately.'))
            if self.selected and self.selection_rule_revision!=revised.REVISION:out.append(('VERSION','Selection generated with older rules','Pending','Regenerate using the revised ten-criterion engine before export.'))
            pop=Counter(g[1] for g in {group(r) for r in e});picked=Counter(g[1] for g in {group(byid[k]) for k in sel})
            for typ,total in sorted(pop.items()):out.append(('R01','Representative mix: '+typ,'Observed',f'{picked[typ]} selected groups / {total} population groups'))
        if any(r['mask']=='Name-only (provisional)' for r in e):out.append(('DATA','Client name-only grouping','Not assessed','Potential same-name collisions or duplicate identities; verify before reliance.'))
        if any(r['status']=='unknown' for r in e):out.append(('DATA','UDIN status not supplied','Not assessed','Unknown status is not treated as verified active.'))
        if any(not r['engagement'] for r in e):out.append(('DATA','Engagement references absent','Not assessed','Distinct UDINs remain separate instances; client/service groups determine the count.'))
        if any(r.get('intake_notes') for r in self.rows):out.append(('DATA','Import notes / saved formula values','Not assessed','Review the import notes. Saved formula results may be stale; missing results are not invented.'))
        out.append(('R01','Reviewer representative judgement',('Confirmed by reviewer' if self.s.project()['mode']=='professional' else 'Confirmed (demo)') if self.rep else 'Not assessed',self.rep or 'Review proposed samples before use.'))
        return out
    def modify(self,add=None,remove=None,reason=''):
        super().modify(add,remove,reason)
        if self.partial_intake():revised.reasons(self)
        return self.results()
    def mark_selection_evidence(self,id,changes,reason):
        """Confirm actual facts for one identified engagement; no Form 1 entry."""
        if not reason.strip():raise ValueError('Enter the evidence reference or reviewer confirmation.')
        r=next(x for x in self.rows if x['id']==id);new=r.copy()
        for k,v in changes.items():
            if k=='entity':
                if v not in ('','listed','central psu','state psu','central cooperative society','other'):raise ValueError('Select a valid entity type.')
                new[k]=v
            elif k in ('tender','advisory'):
                if v not in ('','Yes','No'):raise ValueError('Choose Yes, No or Unknown.')
                new[k]=v
            elif k=='concentration':
                parsed=number(v)
                if str(v).strip() and (parsed is None or parsed>100):raise ValueError('Revenue contribution must be 0–100 percent, or blank.')
                new[k]=parsed
            elif k=='turnover':
                parsed=number(v)
                if str(v).strip() and parsed is None:raise ValueError('Enter nonnegative turnover in crore, or blank.')
                new[k]=parsed
            elif k=='highest':new[k]=bool(v)
            elif k=='category':
                if v not in ('',*'ABCDEFGHIJK'):raise ValueError('Select an optional A–K category.')
                new[k]=v
        if new==r:return
        new['rule_evidence']=reason;self.history.append(('correction',id,r.copy(),new.copy(),reason));r.update(new)
        for rule in revised.FACT_RULES:self.facts[rule]=('Information Pending','')
        self.touch('Reviewer confirmed sample-selection evidence')
    def confirm_custom_type(self,description,service,reason):
        service=service.strip()
        if not description.strip() or not service or not reason.strip() or len(service)>100 or norm(service) in ('unclassified','non assurance'):raise ValueError('Enter verified assurance service type, description and reason.')
        from .intake import SERVICES
        service=next((x for x in SERVICES if norm(x)==norm(service)),service)
        service=next((r['service'] for r in self.rows if norm(r['service'])==norm(service)),service)
        changed=0
        for r in self.rows:
            if r['description']==description and r['service']=='Unclassified' and not r['excluded']:
                old=r.copy();r.update(service=service,resolution=reason);self.history.append(('correction',r['id'],old,r.copy(),reason));changed+=1
        if changed:self.facts={k:('Information Pending','') for k in self.facts};self.touch('Reviewer confirmed distinct assurance service type')
        return changed
    def approve(self,reason):
        if not reason.strip():raise ValueError('Enter reviewer rationale and acknowledge unassessed criteria.')
        if not self.selected or any(x[2] in ('Pending','Unmet') for x in self.results()):self.approved=False;raise ValueError('Known coverage or data exceptions remain. Export the draft or resolve these first.')
        self.rep=reason;self.approved=True;self.s.log('Reviewer finalised provisional selection; unassessed criteria remain')
    def import_status(self):
        """Every imported row is represented, including unmatched masters and unknown years."""
        raw=Counter((r['partner'],r['year']) for r in self.rows);eligible=Counter((r['partner'],r['year']) for r in self.eligible())
        expected=self.expected();extra=sorted(set(raw)-set(expected));partners={p['id'] for p in self.s.partners()}
        def status(p,y):
            if raw[p,y]:
                if p not in partners:return 'Unassigned partner'
                if not y:return 'Signing date missing / invalid'
                if (p,y) not in expected:return 'Outside expected partner-year'
                return 'Received'
            return 'NIL confirmed' if (p,y) in self.nil else 'Not received'
        return [(p,y,raw[p,y],eligible[p,y],status(p,y)) for p,y in expected+extra]
    def allocation_groups(self):
        """Group source records without merging different worksheets, partners, or years."""
        from collections import defaultdict
        by=defaultdict(list);issues=self.issues();eligible={r['id'] for r in self.eligible()}
        for r in self.rows:
            key=(r['hash'],r['sheet'],r.get('source_partner',''),r.get('source_branch',''),r['year'],r['partner'],r['branch'],r['file_year'])
            by[key].append(r)
        result=[]
        for key,rs in by.items():
            counts=Counter(msg for r in rs for msg in issues.get(r['id'],[]))
            result.append(dict(key=key,source=rs[0]['source'],sheet=key[1],source_partner=key[2],source_branch=key[3],year=key[4],partner=key[5],branch=key[6],file_year=key[7],rows=len(rs),eligible=sum(r['id'] in eligible for r in rs),issues=counts,ids=[r['id'] for r in rs]))
        return result
    def allocate_group(self,key,partner='',branch='',clear_year=False,reason=''):
        """Explicit reviewer-confirmed bulk mapping; preserve source fields and signing dates."""
        if not reason.strip():raise ValueError('Enter a reason confirming the signing partner / office.')
        if not (partner or branch or clear_year):raise ValueError('Choose a partner, office or removal of the file-year restriction.')
        if partner and partner not in {p['id'] for p in self.s.partners()}:raise ValueError('Select an existing partner.')
        if branch and branch not in {b['id'] for b in self.s.branches()}:raise ValueError('Select an existing signing office.')
        key=tuple(key);g=next((g for g in self.allocation_groups() if g['key']==key),None)
        if not g:raise ValueError('This source group has changed; reopen Import Status.')
        ids=set(g['ids']);changed=0
        for r in self.rows:
            if r['id'] not in ids:continue
            old=r.copy();new=r.copy()
            if partner:new['partner']=partner
            if branch:new['branch']=branch
            if clear_year:new['file_year']=''
            if new==old:continue
            new['resolution']=reason
            self.history.append(('correction',r['id'],old,new.copy(),reason));r.update(new);changed+=1
        if changed:
            self.facts={k:('Information Pending','') for k in self.facts}
            # Any newly populated group is no longer NIL.
            for r in self.rows:
                if r['id'] in ids:self.nil.pop((r['partner'],r['year']),None)
            self.touch(f'Reviewer confirmed source allocation for {changed} rows')
        return changed
    def unclassified_groups(self):
        c=Counter(r['description'] for r in self.rows if r['service']=='Unclassified' and not r['excluded'])
        return sorted(c.items())
    def classify_group(self,description,service,reason):
        from .intake import SERVICES
        if not description.strip():raise ValueError('Blank descriptions require individual verification.')
        if service not in SERVICES or service=='Unclassified':raise ValueError('Select the verified engagement type.')
        if not reason.strip():raise ValueError('Enter a reason for the classification.')
        changed=0
        for r in self.rows:
            if r['description']!=description or r['service']!='Unclassified' or r['excluded']:continue
            old=r.copy();new=dict(r,service=service,resolution=reason);self.history.append(('correction',r['id'],old,new.copy(),reason));r.update(new);changed+=1
        if changed:
            self.facts={k:('Information Pending','') for k in self.facts};self.touch(f'Reviewer classified {changed} source rows')
        return changed
    def set_nil(self,partner,year,reason):
        if not reason.strip():raise ValueError('NIL requires a reviewer reason.')
        if any(r['partner']==partner and r['year']==year for r in self.rows):raise ValueError('Source records exist for this partner/year.')
        self.nil[(partner,year)]=reason;self.touch('Partner-year NIL confirmed')

def enable_focus(s):
    if isinstance(s.engine,FocusedEngine):return s
    old=s.engine;new=FocusedEngine(s);new.__dict__.update(old.__dict__);new.requested=0;s.engine=new
    if old.rows:
        new.touch('Legacy project migrated to selection-only workflow; regenerate proposal')
        new.declared={};new.form1={};new.facts={k:('Information Pending','') for k in new.facts}
    return s
