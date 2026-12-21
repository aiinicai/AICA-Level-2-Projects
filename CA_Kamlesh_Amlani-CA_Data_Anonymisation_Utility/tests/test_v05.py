import json
import pytest
from core.engine import Mapping, Finance, run_batch, Blocked

def test_reconciliation(tmp_path):
    a=tmp_path/'a.txt'; b=tmp_path/'b.json'
    a.write_text('pan^name^amount\nABCDE1234F^Synthetic Person^10.25\n')
    b.write_text('{"pan":"ABCDE1234F","name":"Synthetic Person","amount":10.25}')
    r=run_batch([a,b],tmp_path/'out',Mapping(),Finance(),reconciliation_groups=[[(1,'amount'),(2,'amount')]])
    assert json.loads((r/'review.json').read_text())['reconciliation']==[{'status':'matched','source_count':2}]
    b.write_text('{"amount":11}')
    with pytest.raises(Blocked):run_batch([a,b],tmp_path/'bad',Mapping(),Finance(),reconciliation_groups=[[(1,'amount'),(2,'amount')]])
    assert not list((tmp_path/'bad').iterdir())

def test_gstin(tmp_path):
    a=tmp_path/'a.json';a.write_text('{"gstin":"27ABCDE1234F1Z5","legalName":"Synthetic Traders","bankAccountNumber":"001234567890"}')
    r=run_batch([a],tmp_path/'out',Mapping())
    assert '27ABCDE1234F1Z5' not in (r/'output_001.json').read_text()

def test_case_residual(tmp_path):
    a=tmp_path/'a.json';a.write_text('{"name":"Synthetic Person","note":"synthetic person"}')
    with pytest.raises(Blocked):run_batch([a],tmp_path/'out',Mapping(),approved_fields=['note'])
