import pytest
from core.review import manifest,approve,verify_approval

def test_approval_recheck(tmp_path):
    p=tmp_path/'output_001.txt';p.write_text('synthetic')
    approve(tmp_path,manifest(tmp_path),True)
    assert verify_approval(tmp_path)
    p.write_text('changed');assert not verify_approval(tmp_path)

def test_unexpected_file(tmp_path):
    (tmp_path/'output_001.txt').write_text('synthetic');h=manifest(tmp_path)
    (tmp_path/'private.vault').write_text('synthetic')
    with pytest.raises(ValueError):approve(tmp_path,h,True)

def test_symlink(tmp_path):
    p=tmp_path/'output_001.txt';p.write_text('synthetic')
    try:(tmp_path/'output_002.txt').symlink_to(p)
    except OSError:pytest.skip('symlink permission unavailable')
    with pytest.raises(ValueError):manifest(tmp_path)
