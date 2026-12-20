from pathlib import Path
import pytest
from core.engine import Mapping, run_batch, Blocked

def test_contextual_account_labels():
    for label in ('Bank account number','Bank account no.','A/c no.','Account number'):
        m=Mapping();m.discover(label+': 123456789012345')
        assert m.values['123456789012345'].startswith('BANK_')

def test_batch_blocks_overflow(tmp_path,monkeypatch):
    import core.engine as e
    from types import SimpleNamespace
    source=tmp_path/'source.pdf';source.write_bytes(b'synthetic')
    monkeypatch.setattr(e,'load',lambda *a: 'Name: Fictional Person')
    monkeypatch.setattr(e,'pdf_module',lambda: SimpleNamespace(anonymise_pdf=lambda *a,**kw: {'status':'review_required','counts':{'layout_overflow':1}}))
    out=tmp_path/'review'
    with pytest.raises(Blocked,match='exceeds available space'):run_batch([source],out,Mapping())
    assert not list(out.iterdir())

def test_inline_labels():
    m=Mapping();m.discover('Assessee: Fictional Person PAN: ABCDE1234F\nDeductor: Fictional Company TAN: ABCD12345E\nBank account 00112233445566 credited.')
    assert set(m.values)=={'Fictional Person','Fictional Company','ABCDE1234F','ABCD12345E','00112233445566'}
