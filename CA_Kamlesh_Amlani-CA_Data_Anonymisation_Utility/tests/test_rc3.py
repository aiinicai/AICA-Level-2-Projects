from core.restore_files import restore_batch
import json

def test_batch(tmp_path):
    p=tmp_path/'reply.json';p.write_text('{"name":"IDENTITY_ABC","amount":10.2500}')
    q=tmp_path/'reply.txt';q.write_text('IDENTITY_ABC IDENTITY_UNKNOWN')
    r=tmp_path/'reply.pdf';r.write_bytes(b'unsupported')
    d,report=restore_batch([p,q,r],tmp_path,{'Synthetic Person':'IDENTITY_ABC'})
    assert (d/'restored_001.json').read_text()=='{"name":"Synthetic Person","amount":10.2500}'
    assert (d/'restored_002.txt').read_text()=='Synthetic Person IDENTITY_UNKNOWN'
    assert report[1]['unmatched_alias_count']==1
    assert report[2]['status']=='unsupported_or_unsafe'
    assert 'IDENTITY_ABC' in p.read_text()

def test_excel(tmp_path):
    import openpyxl
    p=tmp_path/'a.xlsx';w=openpyxl.Workbook();w.active.append(['IDENTITY_ABC',10.25,'=B1*2']);w.save(p)
    d,r=restore_batch([p],tmp_path,{'=not a formula':'IDENTITY_ABC'})
    w=openpyxl.load_workbook(d/'restored_001.xlsx');assert w.active['A1'].data_type=='s';assert w.active['A1'].value=='=not a formula';assert w.active['C1'].value=='=B1*2'
