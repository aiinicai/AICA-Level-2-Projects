from core.naming import publish_review,next_number
from core.vault import unmatched_aliases

def test_names(tmp_path):
    (tmp_path/'review_001').mkdir()
    stage=tmp_path/'stage';stage.mkdir();(stage/'output_001.csv').write_text('test')
    assert publish_review(stage,tmp_path).name=='review_002'
    assert (tmp_path/'review_002'/'output_001.csv').read_text()=='test'
    assert next_number(tmp_path,'review')==3

def test_wrong_case():
    values={'Synthetic Person':'NAME_ABCDEFGHIJKL'}
    assert not unmatched_aliases('NAME_ABCDEFGHIJKL',values)
    assert unmatched_aliases('PAN_MNOPQRSTUVWX',values)=={'PAN_MNOPQRSTUVWX'}
