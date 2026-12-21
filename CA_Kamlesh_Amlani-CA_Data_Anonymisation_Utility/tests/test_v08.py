from pathlib import Path
import pytest, fitz
from core.document_coverage import rebuild_office,office_text,rebuild_visual_pdf,render_pages
from core.engine import Mapping,Blocked

def test_word(tmp_path):
    from docx import Document
    p=tmp_path/'a.docx';q=tmp_path/'b.docx';d=Document();d.add_paragraph('Synthetic Person ABCDE1234F');d.sections[0].header.paragraphs[0].text='Private header';d.save(p);m=Mapping();m.add('Synthetic Person');before=p.read_bytes();rebuild_office(p,q,m);assert m.values['Synthetic Person'] in str(office_text(q));assert 'ABCDE1234F' not in str(office_text(q));assert p.read_bytes()==before;assert 'Private header' not in Document(q).sections[0].header.paragraphs[0].text

def test_slides(tmp_path):
    from pptx import Presentation
    from pptx.util import Inches
    p=tmp_path/'a.pptx';q=tmp_path/'b.pptx';d=Presentation();s=d.slides.add_slide(d.slide_layouts[6]);s.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text='ABCDE1234F';d.save(p);m=Mapping();rebuild_office(p,q,m);assert m.values['ABCDE1234F'] in str(office_text(q))

def test_visual(tmp_path):
    p=tmp_path/'a.pdf';q=tmp_path/'b.pdf'
    with fitz.open() as d:
        for _ in range(2):d.new_page(width=100,height=100).insert_text((10,20),'SECRET')
        d.save(p)
    before=p.read_bytes();regions={0:[(0,0,200,200)]}
    with pytest.raises(Blocked):rebuild_visual_pdf(p,q,regions,{0})
    assert not q.exists();rebuild_visual_pdf(p,q,regions,{0,1});assert p.read_bytes()==before
    assert render_pages(q)[0].getextrema()==((0,0),(0,0),(0,0))
    with fitz.open(q) as d:assert not any(x.get_text() for x in d)
    with pytest.raises(FileExistsError):rebuild_visual_pdf(p,q,regions,{0,1})
