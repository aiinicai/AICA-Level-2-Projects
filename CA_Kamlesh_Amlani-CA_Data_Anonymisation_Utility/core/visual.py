"""Local visual inspection; selections become literal mapping candidates only."""
from pathlib import Path
from core.engine import Blocked

def page_view(path, index=0, password=None, scale=1.2):
    import fitz
    with fitz.open(path) as doc:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise Blocked('PDF authentication failed')
        if not 0 <= index < len(doc): raise Blocked('Invalid page')
        page=doc[index]
        pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
        return pix.tobytes('ppm'), len(doc)

def selected_text(path,index,box,password=None,scale=1.2):
    import fitz
    with fitz.open(path) as doc:
        if doc.needs_pass and not doc.authenticate(password or ''): raise Blocked('PDF authentication failed')
        page=doc[index]
        rect=fitz.Rect(*(v/scale for v in box)).normalize()*page.derotation_matrix
        value=page.get_textbox(rect).strip()
        if not value: raise Blocked('No selectable text; image redaction is not supported')
        return value
