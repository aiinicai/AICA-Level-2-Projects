"""Presentation-only helpers for the simplified import mapping screen."""
import re
from .intake import parse_date, fy_of, txt, norm

BASIC_FIELDS = ('serial','udin','client','branch','partner','description','signed','turnover','borrowing','networth')
FIELD_LABELS = {'serial':'S.No. (optional)','udin':'UDIN','client':'Name of Client','pan':'Client PAN / Identifier (optional)', 'signed':'Date of Signing of Document','description':'Type of Engagement','status':'UDIN Status (optional)', 'partner':'Name of Signing Partner','branch':'Name of Branch','generated':'UDIN generation date (not signing date)','fy':'Underlying engagement financial year','replacement':'Replacement UDIN','engagement':'Engagement reference','category':'Form 1 category','entity':'Entity type','turnover':'Turnover Rs. in Lakh (or explicitly labelled crore / rupees)','borrowing':'Borrowing Rs. in Lakh (optional)','networth':'Networth Rs. in Lakh (optional)','concentration':'Client revenue share (%)','tender':'Tender assignment','advisory':'Regulatory advisory','portal':'Portal selection'}

def partner_suggestion(filename, partners):
    """Only suggest a unique exact token or full name from the filename. Reviewer confirms."""
    name=norm(filename.split(' / ',1)[0].rsplit('.',1)[0]); words=name.split()
    matches=[]
    for p in partners:
        pid=norm(p['id']); full=norm(p['name']); mrn=norm(p.get('membership_no',''))
        if (pid and pid in words) or (mrn and mrn in words) or (full and (' '+full+' ') in (' '+name+' ')):
            matches.append(p['id'])
    return matches[0] if len(matches)==1 else ''

def mapped_preview(rows, header, mapping, limit=5):
    result=[]
    for r in rows[header+1:]:
        if not any(txt(x) for x in r):continue
        def get(k):
            j=mapping.get(k,-1)
            return r[j] if 0<=j<len(r) else ''
        date=parse_date(get('signed'))
        result.append([txt(get('udin')),txt(get('client')),('Masked' if txt(get('pan')) else '—'),date[8:10]+'-'+date[5:7]+'-'+date[:4] if date else ('Invalid / missing' if 'signed' in mapping else 'Not mapped'),fy_of(date) or '—',txt(get('description')),txt(get('status')) or 'Unknown'])
        if len(result)>=limit:break
    return result

def mapping_error(mapping, partner, branch, focused=True, partial=False):
    if len(set(mapping.values()))!=len(mapping):return 'An Excel column is selected twice. Each field must use a different column.'
    required=('udin',) if partial else ('udin','description','signed') if focused else ('udin','description')
    missing=[FIELD_LABELS[k] for k in required if k not in mapping]
    if missing:return 'Please select the Excel column for: '+', '.join(missing)+'.'
    if focused and not partial:
        if not ('client' in mapping or 'pan' in mapping):return 'Map Client Name or Client PAN / Identifier.'
        if not partner and 'partner' not in mapping:return 'Select Partner above, or map the partner column in the mapping fields.'
        if not branch and 'branch' not in mapping:return 'Select Office / Branch above, or map the signing office column in the mapping fields.'
    return ''
