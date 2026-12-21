import pytest
from core.engine import Finance, Blocked
from core.output_check import verify_amounts
from core.visual import page_view, selected_text

def test_output_check():
    assert verify_amounts([['amount'],['12.50']],[['amount'],['25.00']],'.csv',Finance())==1
    with pytest.raises(Blocked):verify_amounts([['amount'],['12.50']],[['amount'],['24.99']],'.csv',Finance())

def test_visual(tmp_path):
    import fitz
    p=tmp_path/'synthetic.pdf'
    with fitz.open() as d:
        page=d.new_page();page.insert_text((50,50),'Synthetic Name');d.save(p)
    data,n=page_view(p);assert data.startswith(b'P6') and n==1
    assert selected_text(p,0,(40,30,240,80))=='Synthetic Name'
    with pytest.raises(Blocked):selected_text(p,0,(300,300,400,400))
