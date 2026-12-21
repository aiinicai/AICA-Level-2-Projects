from pathlib import Path
import pytest
from core.engine import Mapping, run_batch, Blocked, Finance
from core.review import manifest, approve
from docx import Document
from pptx import Presentation
from pptx.util import Inches

def test_office_common_batch(tmp_path):
    a=tmp_path/'a.docx'; b=tmp_path/'b.pptx'; c=tmp_path/'c.csv'
    d=Document(); d.add_paragraph('Synthetic Person ABCDE1234F'); d.save(a)
    p=Presentation(); slide=p.slides.add_slide(p.slide_layouts[6]); slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1)).text='Synthetic Person ABCDE1234F'; p.save(b)
    c.write_text('name,pan,amount\nSynthetic Person,ABCDE1234F,100\n')
    m=Mapping(); out=run_batch([a,b,c],tmp_path/'out',m)
    from core.document_coverage import office_text
    for f in [out/'output_001.docx',out/'output_002.pptx']:
        t=str(office_text(f)); assert m.values['Synthetic Person'] in t and m.values['ABCDE1234F'] in t
    assert m.values['Synthetic Person'] in (out/'output_003.csv').read_text()
    approve(out,manifest(out),True)

def test_office_finance_blocks(tmp_path):
    a=tmp_path/'a.docx'; d=Document(); d.add_paragraph('100'); d.save(a)
    with pytest.raises(Blocked):run_batch([a],tmp_path/'out',Mapping(),Finance())
    assert not list((tmp_path/'out').glob('review_*'))

def test_lowercase_identifier():
    m=Mapping();m.discover('abcde1234f');assert 'abcde1234f' in m.values
