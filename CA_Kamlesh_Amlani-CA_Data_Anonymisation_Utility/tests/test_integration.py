import json
import pytest
import pymupdf
from core.engine import Mapping, run_batch, Blocked, digest
from plugins.pdf_engine import inspect_pdf

def test_shared_mapping(tmp_path):
    a=tmp_path/'a.txt'; b=tmp_path/'b.json'; c=tmp_path/'c.pdf'
    a.write_text('pan^name\nABCDE1234F^Synthetic Person\n')
    b.write_text(json.dumps({'pan':'ABCDE1234F','name':'Synthetic Person'}))
    with pymupdf.open() as d:
        p=d.new_page(); p.insert_text((50,80),'Synthetic Person',fontsize=12); p.insert_text((50,120),'ABCDE1234F',fontsize=12); d.save(c)
    h=digest(c); m=Mapping(); r=run_batch([a,b,c],tmp_path/'out',m)
    j=json.loads((r/'output_002.json').read_text()); t=inspect_pdf(r/'output_003.pdf')['text']
    for v in j.values():
        assert v in t and v in (r/'output_001.txt').read_text()
    assert digest(c)==h

def test_blocked_batch(tmp_path):
    a=tmp_path/'a.json'; a.write_text('{"name":"Synthetic Person"}')
    from pathlib import Path
    c=Path(__file__).resolve().parents[1]/'fixtures'/'synthetic_scanned.pdf'
    with pytest.raises(Blocked): run_batch([a,c],tmp_path/'out',Mapping())
    assert not list((tmp_path/'out').iterdir())

def test_encrypted_batch(tmp_path):
    from pathlib import Path
    c=Path(__file__).resolve().parents[1]/'fixtures'/'synthetic_encrypted_pw-Test123.pdf'
    m=Mapping()
    r=run_batch([c],tmp_path/'out',m,passwords={c:'Test123'})
    assert not inspect_pdf(r/'output_001.pdf')['blocked']
