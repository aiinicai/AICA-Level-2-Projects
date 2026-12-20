import pytest
from PIL import Image
from core.image_review import read_image,redact_image,ocr_image
from core.engine import Blocked

def test_mask(tmp_path):
    src=tmp_path/'source.png';im=Image.new('RGB',(20,20),'white');im.save(src);before=src.read_bytes();out=tmp_path/'out.png'
    assert redact_image(read_image(src),[(2,3,10,11)],out)['status']=='review_required'
    with Image.open(out) as result:
        assert result.getpixel((2,3))==(0,0,0) and result.getpixel((10,11))==(255,255,255)
        assert not result.info
    assert src.read_bytes()==before
    with pytest.raises(FileExistsError):redact_image(im,[(0,0,1,1)],out)

def test_invalid(tmp_path):
    for boxes in ([],[(-1,0,2,2)],[(0,0,100,100)]):
        with pytest.raises(Blocked):redact_image(Image.new('RGB',(10,10)),boxes,tmp_path/'out.png')
    assert not (tmp_path/'out.png').exists()

def test_ocr_missing():
    with pytest.raises(Blocked):ocr_image(Image.new('RGB',(10,10)),executable='nonexistent-tesseract-test')

def test_ocr_local():
    import shutil
    from PIL import ImageDraw, ImageFont
    if not shutil.which('tesseract'):pytest.skip('Tesseract unavailable')
    im=Image.new('RGB',(700,160),'white');ImageDraw.Draw(im).text((20,20),'SYNTHETIC TEST',font=ImageFont.load_default(size=48),fill='black')
    assert 'SYNTHETIC TEST' in ocr_image(im)
