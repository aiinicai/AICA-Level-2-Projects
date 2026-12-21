"""Separate manual raster workflow; never bypasses the PDF plugin gate."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
import io, math, subprocess, shutil, os, sys
from core.engine import Blocked

def read_image(path):
    with Image.open(path) as im:
        if getattr(im,'n_frames',1)!=1: raise Blocked('Multi-frame image unsupported')
        if im.width*im.height>40_000_000: raise Blocked('Image too large')
        im=ImageOps.exif_transpose(im).convert('RGB')
        return Image.frombytes('RGB',im.size,im.tobytes())

def redact_image(image, boxes, destination):
    if not boxes: raise Blocked('Select at least one region')
    clean=Image.frombytes('RGB',image.size,image.convert('RGB').tobytes())
    draw=ImageDraw.Draw(clean)
    for box in boxes:
        if len(box)!=4 or not all(math.isfinite(x) for x in box): raise Blocked('Invalid region')
        x,y,u,v=box
        if not (0<=x<u<=clean.width and 0<=y<v<=clean.height): raise Blocked('Region outside image')
        draw.rectangle((math.floor(x),math.floor(y),math.ceil(u)-1,math.ceil(v)-1),fill='black')
    buf=io.BytesIO();clean.save(buf,format='PNG')
    with Image.open(io.BytesIO(buf.getvalue())) as check:
        if check.tobytes()!=clean.tobytes(): raise Blocked('Pixel verification failed')
    destination=Path(destination)
    if destination.suffix.lower()!='.png': raise Blocked('PNG output required')
    with destination.open('xb') as f:f.write(buf.getvalue())
    return {'status':'review_required','regions':len(boxes)}

def ocr_image(image, executable=None):
    exe=executable or find_tesseract()
    if not exe: raise Blocked('Local Tesseract not installed')
    buf=io.BytesIO();Image.frombytes('RGB',image.size,image.convert('RGB').tobytes()).save(buf,format='PNG')
    try:
        result=subprocess.run([exe,'stdin','stdout','-l','eng'],input=buf.getvalue(),capture_output=True,timeout=60,check=True)
        return result.stdout.decode('utf-8')
    except (OSError,subprocess.SubprocessError,UnicodeError):raise Blocked('Local OCR failed') from None


def find_tesseract():
    base=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
    candidates=[base/'ocr'/'tesseract.exe',Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Tesseract-OCR'/'tesseract.exe']
    return next((str(p) for p in candidates if p.is_file()),None) or shutil.which('tesseract')
