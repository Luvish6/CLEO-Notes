"""Bounded subprocess for parsing PDFs and converting screenshots for local OCR."""
import base64
import json
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

MAX_INPUT = 5 * 1024 * 1024
MAX_PAGES = 60
MAX_TEXT = 30_000
IMAGE_MIME = {"PNG":"image/png", "JPEG":"image/jpeg", "WEBP":"image/webp"}


def check_image_size(image):
    return 1 <= image.width <= 6000 and 1 <= image.height <= 6000 and image.width * image.height <= 12_000_000


def limit_process():
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (14, 14))


def pdf(data):
    from pypdf import PdfReader
    reader = PdfReader(
        BytesIO(data), strict=True, root_object_recovery_limit=4000,
        xref_stream_maximum_entries=50_000,
    )
    if reader.is_encrypted:
        return {"error":"Password-protected PDFs are not supported."}
    if not 1 <= len(reader.pages) <= MAX_PAGES:
        return {"error":"Choose a PDF with 1 to 60 pages."}
    remaining = MAX_TEXT
    pages = []
    for number,page in enumerate(reader.pages, 1):
        if remaining <= 0:
            break
        text = page.extract_text().strip()[:remaining]
        pages.append({"page":number,"text":text})
        remaining -= len(text) + 2
    return {"pages":pages}


def image_data(data, expected_mime=None):
    from PIL import Image, ImageOps
    with Image.open(BytesIO(data), formats=list(IMAGE_MIME)) as original:
        fmt = original.format
        mime = IMAGE_MIME[fmt]
        if expected_mime and mime != expected_mime:
            return {"error":"The image format does not match its media type."}
        if not check_image_size(original) or getattr(original, "is_animated", False):
            return {"error":"Choose a still image with at most 12 million pixels and sides up to 6000 pixels."}
        original.verify()
    with Image.open(BytesIO(data), formats=[fmt]) as original:
        image = ImageOps.exif_transpose(original).convert("RGB" if fmt == "JPEG" else "RGBA")
        image.info.clear()
        if expected_mime:
            image.thumbnail((512, 512))
        output = BytesIO()
        image.save(output, format=fmt)
    if output.tell() > (256 * 1024 if expected_mime else MAX_INPUT):
        return {"error":"The re-encoded image exceeds the storage limit."}
    return {"mime":mime,"image":base64.b64encode(output.getvalue()).decode("ascii")}


def ocr(data, engine):
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="cleo-ocr-") as directory:
        file = Path(directory) / "screenshot.png"
        with Image.open(BytesIO(data), formats=["PNG","JPEG","WEBP"]) as image:
            if not check_image_size(image):
                return {"error":"Choose a screenshot with at most 12 million pixels."}
            image.convert("L").save(file, format="PNG")
        result = subprocess.run([engine,str(file),"stdout","-l","eng","--psm","11"],
                                capture_output=True,timeout=12,check=False)
        if result.returncode:
            return {"error":"Tesseract could not read the image. Check the local English language data."}
        text = result.stdout[:120_000].decode("utf-8",errors="replace").strip()[:MAX_TEXT]
        if not text:
            return {"error":"No readable text was found in the screenshot."}
        return {"text":text}


def main():
    limit_process()
    payload = sys.stdin.buffer.read(MAX_INPUT + 1)
    if not payload or len(payload) > MAX_INPUT:
        result = {"error":"The attachment exceeds the processing limit."}
    else:
        try:
            operation = sys.argv[1]
            if operation == "pdf":
                result = pdf(payload)
            elif operation == "ocr":
                result = ocr(payload, sys.argv[2])
            else:
                result = image_data(payload, operation.split(":",1)[1] if operation.startswith("thumbnail:") else None)
        except Exception:
            result = {"error":"The document could not be read or exceeds the processing limits."}
    print(json.dumps(result,ensure_ascii=True))


if __name__ == "__main__":
    main()
