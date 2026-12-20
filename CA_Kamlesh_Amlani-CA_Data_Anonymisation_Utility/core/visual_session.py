"""Stage visual outputs under the same local review mechanism as batch outputs."""
import json, secrets, tempfile
from pathlib import Path
from core.engine import digest, Blocked
from core.image_review import read_image, redact_image
from core.document_coverage import rebuild_visual_pdf
from core.review import manifest

def stage_visual(source, root, expected_source, regions, reviewed=None, password=None):
    source, root = Path(source), Path(root)
    if digest(source) != expected_source: raise Blocked('Source changed since preview')
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        if source.suffix.lower() == '.pdf':
            result = rebuild_visual_pdf(source, stage/'output_001.pdf', regions, reviewed, password)
        else:
            result = redact_image(read_image(source), regions, stage/'output_001.png')
        if digest(source) != expected_source: raise Blocked('Source changed since preview')
        (stage/'review.json').write_text(json.dumps({'status':'review_required','workflow':'irreversible_visual_masking','warning':'Inspect all pixels; no identity restoration or automated confidentiality assurance', 'result':result},indent=2),encoding='utf-8')
        expected = manifest(stage)
        from core.naming import publish_review
        final = publish_review(stage,root)
        return final, expected
