from core.engine import Mapping,run_batch
from core.document_coverage import office_text
from core.vault import restore_text

def test_cross_format(tmp_path):
    from docx import Document
    from pptx import Presentation
    from pptx.util import Inches
    text='Name: Synthetic Person\nPAN: ABCDE1234F\nDeductor: Synthetic Company\nBank account: 00112233445566\nAmount: INR 123,456.00'
    d=Document()
    for line in text.splitlines():d.add_paragraph(line)
    a=tmp_path/'a.docx';d.save(a)
    p=Presentation();p.slides.add_slide(p.slide_layouts[6]).shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(5)).text=text
    b=tmp_path/'b.pptx';p.save(b)
    m=Mapping();out=run_batch([a],tmp_path,m);first=dict(m.values);out2=run_batch([b],tmp_path,m)
    assert first==m.values and len(first)==4
    assert first['Synthetic Person'].startswith('PERSON_') and first['00112233445566'].startswith('BANK_')
    for f in [out/'output_001.docx',out2/'output_001.pptx']:
        actual='\n'.join(office_text(f));assert restore_text(actual,m.values)==text
