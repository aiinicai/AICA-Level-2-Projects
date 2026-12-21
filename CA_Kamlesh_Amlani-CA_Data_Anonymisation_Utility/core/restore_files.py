"""Local restoration of supported AI response files; never overwrite inputs."""
import csv, json, re, tempfile, shutil, hashlib
from pathlib import Path
from .vault import restore_text
SUPPORTED={'.txt','.md','.csv','.json','.xlsx','.docx','.pptx'}
ALIAS=re.compile(r'\b(?:IDENTITY|PAN|PERSON|NAME|COMPANY|GSTIN|TAN|EMAIL|PHONE|MOBILE|ADDRESS|BANK|AADHAAR)_[A-Z0-9_]+\b',re.I)
def restore_batch(paths, root, values):
    if not values: raise ValueError('No mapping available')
    paths=[Path(p) for p in paths]; root=Path(root)
    if not paths or not root.is_dir(): raise ValueError('Select files and output folder')
    stage=Path(tempfile.mkdtemp(prefix='private_restore_',dir=root)); report=[]
    try:
        for i,p in enumerate(paths,1):
            ext=p.suffix.lower(); count=0; unmatched=set()
            if not p.is_file() or p.is_symlink() or ext not in SUPPORTED:
                report.append({'input':i,'status':'unsupported_or_unsafe'});continue
            dest=stage/f'restored_{i:03d}{ext}'
            def replace(s):
                nonlocal count
                unmatched.update(a for a in ALIAS.findall(s) if a not in values.values())
                count+=sum(s.count(a) for a in values.values())
                return restore_text(s,values)
            try:
                before=hashlib.sha256(p.read_bytes()).digest()
                if ext in {'.txt','.md'}: dest.write_text(replace(p.read_text(encoding='utf-8-sig')),encoding='utf-8')
                elif ext=='.csv':
                    with p.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.reader(f))
                    with dest.open('w',encoding='utf-8',newline='') as f: csv.writer(f).writerows([[replace(s) for s in row] for row in rows])
                elif ext=='.json':
                    # Preserve numeric lexemes and keys; replace only JSON string values.
                    raw=p.read_text(encoding='utf-8-sig'); json.loads(raw)
                    pattern=r'"(?:\\.|[^"\\])*"'
                    def token(m):
                        if raw[m.end():].lstrip().startswith(':'): return m.group()
                        return json.dumps(replace(json.loads(m.group())),ensure_ascii=False)
                    dest.write_text(re.sub(pattern,token,raw),encoding='utf-8');json.loads(dest.read_text(encoding='utf-8'))
                elif ext=='.xlsx':
                    import openpyxl
                    w=openpyxl.load_workbook(p)
                    for sheet in w.worksheets:
                        for row in sheet.iter_rows():
                            for cell in row:
                                if cell.data_type=='s' and isinstance(cell.value,str):
                                    cell.value=replace(cell.value);cell.data_type='s'
                    w.save(dest);w.close()
                else:
                    # OOXML: modify text nodes only, retaining package parts and styles.
                    import zipfile
                    from lxml import etree
                    ns='http://schemas.openxmlformats.org/wordprocessingml/2006/main' if ext=='.docx' else 'http://schemas.openxmlformats.org/drawingml/2006/main'
                    with zipfile.ZipFile(p) as z,zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as out:
                        if len(z.infolist())>10000 or sum(x.file_size for x in z.infolist())>200_000_000: raise ValueError('Package too large')
                        for item in z.infolist():
                            data=z.read(item)
                            if item.filename.endswith('.xml') and item.filename.startswith('word/' if ext=='.docx' else 'ppt/'):
                                tree=etree.fromstring(data,etree.XMLParser(resolve_entities=False,no_network=True))
                                if tree.getroottree().docinfo.doctype: raise ValueError('DTD unsupported')
                                for node in tree.iter('{'+ns+'}t'):
                                    if node.text: node.text=replace(node.text)
                                data=etree.tostring(tree,encoding='UTF-8',xml_declaration=True)
                            out.writestr(item,data)
                if hashlib.sha256(p.read_bytes()).digest()!=before: raise ValueError('Source changed')
                report.append({'input':i,'output':dest.name,'status':'review_required','matches':count,'unmatched_alias_count':len(unmatched)})
            except Exception:
                dest.unlink(missing_ok=True);report.append({'input':i,'status':'blocked'})
        (stage/'private_review.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        return stage,report
    except Exception:
        shutil.rmtree(stage);raise
