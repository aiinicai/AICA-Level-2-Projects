from pathlib import Path
from core.engine import Mapping,run_batch,load

def test_pdf_aliases(tmp_path):
    source=Path(__file__).resolve().parents[1]/'fixtures/synthetic_basic.pdf'
    m=Mapping(); out=run_batch([source],tmp_path,m)
    text=load(out/'output_001.pdf')
    assert 'Ravi' not in text
    assert '1,23,456.00' in text and '7,89,000.50' in text
    assert m.values['Ravi'] != m.values['Ravi Kumar']
    assert m.values['Ravi Kumar'] in text

def test_alias_only_observed():
    m=Mapping(); text='Assessee: Ravi Kumar Sharma\nRavindra is unrelated\nRavi Kumar'
    m.discover(text);m.discover_pdf_aliases(text)
    assert 'Ravi Kumar' in m.values and 'Ravindra' not in m.values
