"""Conservative local reconstruction tools. Outputs are never approved for sharing."""
from pathlib import Path
import io, re, zipfile
from PIL import Image, ImageDraw
from core.engine import Blocked, PATTERNS, digest
from core.image_review import redact_image, ocr_image

def office_text(path):
    # Extract visible text only; original package is never copied.
    from docx import Document
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    path=Path(path)
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>100_000_000: raise Blocked('Office package too large')
        if any(i.flag_bits & 1 for i in z.infolist()): raise Blocked('Encrypted package unsupported')
    if path.suffix.lower()=='.docx':
        d=Document(path)
        return [p.text for p in d.paragraphs]+[' | '.join(c.text for c in r.cells) for t in d.tables for r in t.rows]
    if path.suffix.lower()=='.pptx':
        p=Presentation(path); result=[]
        for slide in p.slides:
            lines=[]
            for shape in slide.shapes:
                if shape.shape_type==MSO_SHAPE_TYPE.GROUP: raise Blocked('Grouped shapes unsupported')
                if shape.has_text_frame: lines.append(shape.text)
                elif shape.has_table: lines.extend(' | '.join(c.text for c in r.cells) for r in shape.table.rows)
                else: raise Blocked('Non-text slide shape unsupported')
            result.append('\n'.join(lines))
        return result
    raise Blocked('Unsupported Office format')

def rebuild_office(source,destination,mapping):
    source,destination=Path(source),Path(destination); h=digest(source)
    if source.suffix.lower()!=destination.suffix.lower(): raise Blocked('Extension mismatch')
    text=office_text(source)
    for line in text: mapping.discover(line)
    converted=[mapping.replace(line) for line in text]
    for line in converted:
        if any(k.casefold() in line.casefold() for k in mapping.values) or any(re.search(p,line,re.I) for p in PATTERNS.values()): raise Blocked('Residual identifier')
    if source.suffix.lower()=='.docx':
        from docx import Document
        d=Document()
        for line in converted:d.add_paragraph(line)
    else:
        from pptx import Presentation
        from pptx.util import Inches
        d=Presentation()
        for line in converted:
            s=d.slides.add_slide(d.slide_layouts[6]); s.shapes.add_textbox(Inches(.5), Inches(.5), Inches(9), Inches(6)).text=line
    buf=io.BytesIO();d.save(buf)
    if digest(source)!=h:raise Blocked('Source changed')
    with destination.open('xb') as f:f.write(buf.getvalue())
    return {'status':'review_required','warning':'Text-only reconstruction; layout, omitted content and unknown identities require review'}

def render_pages(source,password=None):
    import fitz
    with fitz.open(source) as d:
        if d.needs_pass and not d.authenticate(password or ''):raise Blocked('Authentication failed')
        if not 0<len(d)<=30:raise Blocked('Visual workflow limited to 30 pages')
        pages=[]; total=0
        for p in d:
            if p.rect.width*p.rect.height*4>20_000_000:raise Blocked('Page too large')
            pix=p.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False)
            total+=pix.width*pix.height
            if total>60_000_000:raise Blocked('Document too large')
            pages.append(Image.frombytes('RGB',(pix.width,pix.height),pix.samples))
        return pages

def rebuild_visual_pdf(source,destination,regions,reviewed,password=None):
    import fitz, tempfile
    source,destination=Path(source),Path(destination); h=digest(source)
    if destination.suffix.lower()!='.pdf':raise Blocked('PDF output required')
    pages=render_pages(source,password)
    if set(reviewed)!=set(range(len(pages))) or not any(regions.values()) or not set(regions)<=set(range(len(pages))):raise Blocked('Review every page and select at least one mask')
    with fitz.open() as out, tempfile.TemporaryDirectory() as tmp:
        for i,im in enumerate(pages):
            if regions.get(i):
                p=Path(tmp)/f'{i}.png';redact_image(im,regions[i],p); data=p.read_bytes()
            else:
                b=io.BytesIO();im.save(b,format='PNG');data=b.getvalue()
            page=out.new_page(width=im.width/2,height=im.height/2);page.insert_image(page.rect,stream=data)
        raw=out.tobytes(garbage=4,deflate=True)
    with fitz.open(stream=raw,filetype='pdf') as check:
        if len(check)!=len(pages) or any(p.get_text().strip() or len(p.get_images())!=1 for p in check):raise Blocked('Rebuild verification failed')
    if digest(source)!=h:raise Blocked('Source changed')
    with destination.open('xb') as f:f.write(raw)
    return {'status':'review_required','pages':len(pages),'warning':'Image-only PDF; unknown visual identifiers require full review'}
