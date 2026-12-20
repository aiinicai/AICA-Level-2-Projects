from pathlib import Path
import pytest
from PIL import Image
from core.engine import digest, Blocked
from core.visual_session import stage_visual
from core.review import approve

def test_visual_review(tmp_path):
    p=tmp_path/'synthetic.png'; Image.new('RGB',(20,20),'white').save(p)
    h=digest(p); folder, expected=stage_visual(p,tmp_path/'review',h,[(0,0,10,10)])
    assert digest(p)==h
    with Image.open(folder/'output_001.png') as im: assert im.getpixel((2,2))==(0,0,0)
    approve(folder,expected,True)
    assert (folder/'local_review_approval.json').exists()

def test_visual_changed_source(tmp_path):
    p=tmp_path/'synthetic.png'; Image.new('RGB',(20,20),'white').save(p); h=digest(p)
    Image.new('RGB',(20,20),'red').save(p)
    with pytest.raises(Blocked): stage_visual(p,tmp_path/'review',h,[(0,0,10,10)])
    assert not (tmp_path/'review').exists()

def test_pdf_visual_review(tmp_path):
    import fitz
    p=tmp_path/'synthetic.pdf'
    with fitz.open() as d:
        d.new_page(width=100,height=100).insert_text((10,20),'Synthetic');d.save(p)
    h=digest(p)
    with pytest.raises(Blocked):stage_visual(p,tmp_path/'review',h,{0:[(0,0,100,100)]},set())
    assert not list((tmp_path/'review').iterdir())
    folder,expected=stage_visual(p,tmp_path/'review',h,{0:[(0,0,100,100)]},{0})
    assert digest(p)==h
    with fitz.open(folder/'output_001.pdf') as d:assert not d[0].get_text()
    approve(folder,expected,True)
