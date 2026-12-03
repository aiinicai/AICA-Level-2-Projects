"""Independent fictional data definition; not an official UDIN format."""
from collections import Counter
COUNTS=[118,102,87,96,64,109,97,91,104,72,121,113,98,128,100]
YEARS=['2022-23','2023-24','2024-25']; BRANCHES=['B1','B1','B2','B3','B2']
TYPES=['Statutory Audit','Tax Audit','Central Statutory Audit - Bank','Central Statutory Audit - Insurance','Internal Audit','Concurrent Audit','Stock Audit','Trust Audit','GST Audit','Certification','Systems Audit','Special Audit']
HEADERS=['UDIN','Client Name','PAN','Membership Number','Signing Location','Signing Date','Generation Date','Engagement FY','Document Description','UDIN Status','Engagement ID','Form 1 Category','Entity Type','Turnover Crore','Revenue Share Percent','Tender','Regulatory Advisory','Portal Mandatory','Replacement UDIN']
ALT=['UDIN No','Entity Name','Client Identifier','MRN','Office','Document Date','Generated On','Audit Period','Nature of Assignment','Status','Assignment ID','Client Category','Special Entity Type','Client Turnover Crore','Client Revenue Percent','Tender Assignment','FRRB Advisory','Portal Selected','Replaced By']

def fixture():
    files=[];expected=[];corrections=[]
    for p in range(5):
        for y,fy in enumerate(YEARS):
            rows=[];n=COUNTS[p*3+y]
            for j in range(n):
                typ=TYPES[j%len(TYPES)];i=0 if j==1 else j;client=f'P{p+1}-{i:03}';uid=f'DEMO-UDIN-P{p+1}-{y+1}-{j:03}';ent='other';cat='K'
                if j%12==2:ent='bank';cat='A'
                if j%12==3:ent='insurance';cat='A'
                if i in (0,12,24) and p==0:ent=['listed','central psu','state psu'][(i//12)];cat='D' if i==0 else 'C'
                if i==0 and p==2:ent='listed';cat='D'
                if i==0 and p==3:ent='central cooperative society';cat='C'
                date=f'15-07-{2022+y}';prev=f'{2021+y}-{(2022+y)%100:02}'
                v=[uid,'Demo Client '+client,'DEMO-PAN-'+client,f'0XXX{p+1:02}',BRANCHES[p],date,f'17-07-{2022+y}',prev,typ,'Active',f'DEMO-ENG-P{p+1}-{y+1}-{j:03}',cat,ent,9999 if p==0 and y==2 and j==0 else 20+j,15 if p==1 and i==0 else 1,'Yes' if p==4 and y==1 and j==4 else 'No','Yes' if p==3 and y==2 and j==5 else 'No','Yes' if p==1 and y==2 and j==6 else 'No','']
                rows.append(v)
            # Explicit expected data derived from fixture definition, not importer.
            if p==0 and y==0:rows[-1]=rows[0][:] # same UDIN
            if p==0 and y==1:
                u=rows[-1][0];rows[-1]=rows[0][:];rows[-1][0]=u # second document, same engagement
            if p==1 and y==0:
                rows[-1][9]='Revoked';corrections.append({'udin':rows[-1][0],'note':'Revoked; fixture states underlying engagement remains eligible; confirm active synthetic replacement separately or retain unresolved.'})
            if p==2 and y==0:
                original=rows[-1][2];rows[-1][2]='';corrections.append({'udin':rows[-1][0],'field':'identifier','value':original})
            if p==3 and y==0:
                original=rows[-1][8];rows[-1][8]='Miscellaneous assurance document';corrections.append({'udin':rows[-1][0],'field':'service','value':original})
            if p==4 and y==0:rows[-1][8]='Tax return preparation'
            for j,v in enumerate(rows):
                if j==n-1 and y==0:continue # duplicate, revoked, missing identity, ambiguous, non-assurance
                if j==n-1 and p==0 and y==1:continue # multiple UDIN same engagement
                expected.append(v)
            files.append((p,y,rows))
    return files,expected,corrections
