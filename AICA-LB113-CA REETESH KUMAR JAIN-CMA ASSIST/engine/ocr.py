"""
OCR for scanned audit reports.

Order of engines tried (first one that works wins):
  1. Windows built-in OCR (Windows 10/11, offline, nothing to install)
  2. Tesseract OCR, if installed (https://github.com/UB-Mannheim/tesseract/wiki)
  3. AI vision OCR (Anthropic / OpenAI) - ONLY if the user has switched on
     "Allow AI to read scanned pages" in Settings, because the page images
     (client data) leave the computer.

Each engine returns words with positions; `words_to_text` rebuilds the
printed rows (label ... amounts) so the normal keyword extraction can run.
"""
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

RENDER_SCALE = 300 / 72  # 300 dpi

WINDOWS_OCR_PS1 = r'''
param([string]$listFile, [string]$outFile)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Foundation.IAsyncOperation`1, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.RandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
Function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($engine -eq $null) {
    try {
        $null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language 'en-US'))
    } catch {}
}
if ($engine -eq $null) { throw "Windows OCR engine not available (no OCR language installed)" }
$pages = New-Object System.Collections.ArrayList
foreach ($path in Get-Content -Encoding UTF8 $listFile) {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    if ($bitmap.BitmapPixelFormat -ne [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8) {
        $bitmap = [Windows.Graphics.Imaging.SoftwareBitmap]::Convert($bitmap, [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8)
    }
    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $words = New-Object System.Collections.ArrayList
    foreach ($line in $result.Lines) {
        foreach ($w in $line.Words) {
            $r = $w.BoundingRect
            [void]$words.Add(@{ t = $w.Text; x = [double]$r.X; y = [double]$r.Y; w = [double]$r.Width; h = [double]$r.Height })
        }
    }
    [void]$pages.Add(@{ words = $words })
    $stream.Dispose()
}
ConvertTo-Json -InputObject $pages -Depth 6 -Compress | Set-Content -Encoding UTF8 $outFile
'''


class OcrUnavailable(Exception):
    pass


# ------------------------------------------------------------------ helpers
def render_pages(pdf_path, max_pages=12):
    """Render PDF pages to PIL images at ~300 dpi (pypdfium2 ships with pdfplumber)."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(pdf_path)
    images = []
    for i in range(min(len(pdf), max_pages)):
        page = pdf[i]
        img = page.render(scale=RENDER_SCALE).to_pil().convert("L")
        images.append(img)
    pdf.close()
    return images


def words_to_text(pages):
    """pages: [[{t,x,y,w,h}, ...], ...] -> text with one printed row per line."""
    out = []
    for words in pages:
        words = [w for w in words if str(w.get("t", "")).strip()]
        if not words:
            continue
        heights = sorted(w["h"] for w in words)
        tol = max(4.0, heights[len(heights) // 2] * 0.55)
        words.sort(key=lambda w: (w["y"] + w["h"] / 2, w["x"]))
        rows, cur, cur_y = [], [], None
        for w in words:
            cy = w["y"] + w["h"] / 2
            if cur and abs(cy - cur_y) > tol:
                rows.append(cur)
                cur = []
            if not cur:
                cur_y = cy
            cur.append(w)
            cur_y = (cur_y * (len(cur) - 1) + cy) / len(cur)
        if cur:
            rows.append(cur)
        for row in rows:
            row.sort(key=lambda w: w["x"])
            line = " ".join(clean_token(w["t"]) for w in row)
            line = re.sub(r"(\d[,.])\s+(?=\d)", r"\1", line)  # '1, 65,00,000' -> '1,65,00,000'
            out.append(line)
        out.append("")
    return "\n".join(out)


def clean_token(t):
    """Fix common OCR slips inside amounts: O->0, l/I->1, stray spaces, '.' used for ',' in Indian grouping."""
    s = t.strip()
    if re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}[.,]?", s):
        return s  # a date such as 31.03.2025
    digits = sum(ch.isdigit() for ch in s)
    if digits >= max(2, len(s) // 2):
        s = (s.replace("O", "0").replace("o", "0").replace("l", "1").replace("I", "1")
             .replace("S", "5").replace("’", "").replace("'", ""))
        # 12.34.567 (dots as grouping) -> 12,34,567
        if s.count(".") >= 2:
            head, _, tail = s.rpartition(".")
            s = head.replace(".", ",") + ("." + tail if len(tail) <= 2 else "," + tail)
    return s


# ------------------------------------------------------------------ engines
def ocr_windows(images):
    if not sys.platform.startswith("win"):
        raise OcrUnavailable("Windows OCR is only available on Windows")
    tmp = tempfile.mkdtemp(prefix="cma_ocr_")
    try:
        paths = []
        for i, img in enumerate(images):
            p = os.path.join(tmp, f"page_{i + 1}.png")
            im = img.convert("RGB")
            im.thumbnail((3000, 3000))  # stay within Windows OCR's maximum image size
            im.save(p)
            paths.append(p)
        lst = os.path.join(tmp, "pages.txt")
        with open(lst, "w", encoding="utf-8") as f:
            f.write("\n".join(paths))
        ps1 = os.path.join(tmp, "ocr.ps1")
        with open(ps1, "w", encoding="utf-8-sig") as f:
            f.write(WINDOWS_OCR_PS1)
        out = os.path.join(tmp, "out.json")
        flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", ps1, lst, out],
            capture_output=True, text=True, timeout=600, creationflags=flags)
        if proc.returncode != 0 or not os.path.exists(out):
            raise OcrUnavailable("Windows OCR failed: " + (proc.stderr or proc.stdout or "")[-300:])
        with open(out, encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, dict):
            data = [data]
        pages = []
        for pg in data:
            ws = pg.get("words") or []
            if isinstance(ws, dict):
                ws = [ws]
            pages.append([{"t": w["t"], "x": w["x"], "y": w["y"], "w": w["w"], "h": w["h"]} for w in ws])
        return pages
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def find_tesseract():
    exe = shutil.which("tesseract")
    if exe:
        return exe
    for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")):
        if os.path.exists(p):
            return p
    return None


def ocr_tesseract(images):
    exe = find_tesseract()
    if not exe:
        raise OcrUnavailable("Tesseract is not installed")
    tmp = tempfile.mkdtemp(prefix="cma_tess_")
    flags = 0x08000000 if sys.platform.startswith("win") else 0
    try:
        pages = []
        for i, img in enumerate(images):
            p = os.path.join(tmp, f"page_{i + 1}.png")
            img.save(p)
            proc = subprocess.run([exe, p, "stdout", "--psm", "6", "tsv"], capture_output=True, text=True,
                                  timeout=300, creationflags=flags)
            if proc.returncode != 0:
                raise OcrUnavailable("Tesseract failed: " + proc.stderr[-300:])
            words = []
            for line in proc.stdout.splitlines()[1:]:
                parts = line.split("\t")
                if len(parts) == 12 and parts[11].strip() and parts[0] == "5":
                    words.append({"t": parts[11], "x": float(parts[6]), "y": float(parts[7]),
                                  "w": float(parts[8]), "h": float(parts[9])})
            pages.append(words)
        return pages
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


AI_OCR_PROMPT = (
    "This is a page of an Indian audited financial statement (balance sheet, profit and loss, trading account or "
    "auditor's report). Transcribe it as plain text, one printed row per line: the particulars first, then every "
    "amount on that row exactly as printed (keep commas and brackets), in column order. For two-sided (T-format) "
    "accounts keep the left side then the right side on the same line. Keep headings such as 'Balance Sheet as at "
    "31st March 2025' and the unit line (e.g. 'Amount in Rs.'). Keep auditor's opinion text. Output only the "
    "transcription - no commentary, no markdown, no tables.")


def _png_b64(img, max_side=1800):
    im = img.copy()
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def ocr_ai(images, settings):
    if not settings or not settings.get("ai_ocr") or not settings.get("api_key"):
        raise OcrUnavailable("AI page reading is switched off in Settings")
    provider = settings.get("provider", "Anthropic")
    texts = []
    for img in images:
        b64 = _png_b64(img)
        if provider == "Anthropic":
            body = {"model": settings.get("model") or "claude-sonnet-5-5", "max_tokens": 4000,
                    "messages": [{"role": "user", "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                        {"type": "text", "text": AI_OCR_PROMPT}]}]}
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                headers={"x-api-key": settings["api_key"], "anthropic-version": "2023-06-01",
                         "content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
            texts.append("".join(b.get("text", "") for b in data.get("content", [])))
        else:
            body = {"model": settings.get("model") or "gpt-4o-mini", "max_tokens": 4000,
                    "messages": [{"role": "user", "content": [
                        {"type": "text", "text": AI_OCR_PROMPT},
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}]}]}
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
                headers={"Authorization": f"Bearer {settings['api_key']}", "content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
            texts.append(data["choices"][0]["message"]["content"])
    return "\n\n".join(texts)


def ocr_pdf(pdf_path, settings=None):
    """Return (text, engine_name). Raises OcrUnavailable with guidance if every engine fails."""
    images = render_pages(pdf_path)
    if not images:
        raise OcrUnavailable("The PDF has no pages.")
    errors = []
    for name, fn in (("Windows OCR", ocr_windows), ("Tesseract OCR", ocr_tesseract)):
        try:
            pages = fn(images)
            text = words_to_text(pages)
            if len(text.strip()) > 50:
                return text, name
            errors.append(f"{name}: no text recognised")
        except OcrUnavailable as e:
            errors.append(str(e))
        except Exception as e:  # noqa
            errors.append(f"{name}: {e}")
    try:
        text = ocr_ai(images, settings)
        if len(text.strip()) > 50:
            return text, "AI page reading"
    except OcrUnavailable as e:
        errors.append(str(e))
    except Exception as e:  # noqa
        errors.append(f"AI page reading: {e}")
    raise OcrUnavailable(
        "This PDF is a scanned image and could not be read automatically.\n"
        + "\n".join("  - " + e for e in errors)
        + "\n\nRemedies: (1) re-scan at 300 dpi or higher, straight and clear; (2) install Tesseract OCR; "
          "(3) switch on 'Allow AI to read scanned pages' in Settings (needs API key and client consent); "
          "or (4) enter the figures in the Excel template.")
