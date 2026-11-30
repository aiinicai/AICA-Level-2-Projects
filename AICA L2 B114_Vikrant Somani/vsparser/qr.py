"""Decode the GST e-invoice QR code (signed JWT whose payload carries the key fields)."""
import base64
import json

from .utils import parse_date, parse_amount


def _b64url(s):
    s += "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s.encode())


def parse_einvoice_payload(raw):
    """raw QR text -> dict of fields, or None."""
    raw = (raw or "").strip()
    if not raw:
        return None
    data = None
    if raw.count(".") == 2 and raw.startswith("ey"):
        try:
            payload = json.loads(_b64url(raw.split(".")[1]))
            data = payload.get("data", payload)
            if isinstance(data, str):
                data = json.loads(data)
            data["Irn"] = data.get("Irn") or payload.get("Irn") or payload.get("irn")
        except Exception:
            data = None
    if data is None:
        try:
            data = json.loads(raw)
        except Exception:
            return None
    if not isinstance(data, dict) or not (data.get("SellerGstin") or data.get("DocNo")):
        return None
    return {
        "supplier_gstin": (data.get("SellerGstin") or "").upper(),
        "buyer_gstin": (data.get("BuyerGstin") or "").upper(),
        "invoice_no": str(data.get("DocNo") or ""),
        "doc_type": data.get("DocTyp") or "",
        "invoice_date": parse_date(data.get("DocDt")),
        "total": parse_amount(data.get("TotInvVal")),
        "irn": data.get("Irn") or "",
        "main_hsn": str(data.get("MainHsnCode") or ""),
    }


def decode_qr_from_images(images):
    """Try each image; return first valid e-invoice dict or None."""
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    det = cv2.QRCodeDetector()
    for img in images:
        arr = np.array(img.convert("RGB"))[:, :, ::-1]
        texts = []
        try:
            ok, dec, _, _ = det.detectAndDecodeMulti(arr)
            if ok:
                texts += [d for d in dec if d]
        except Exception:
            pass
        if not texts:
            try:
                t, _, _ = det.detectAndDecode(arr)
                if t:
                    texts.append(t)
            except Exception:
                pass
        for t in texts:
            r = parse_einvoice_payload(t)
            if r:
                return r
    return None
