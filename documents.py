"""Private document processing with size and runtime limits."""
import base64
import binascii
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from threading import BoundedSemaphore

MAX_INPUT = 5 * 1024 * 1024
WORKER = Path(__file__).with_name("document_worker.py")
WORKER_SLOTS = BoundedSemaphore(2)


def photo_bytes(value):
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        data = b""
    if not 0 < len(data) <= MAX_INPUT:
        raise ValueError("Upload a PNG, JPEG or WebP image up to 5 MB.")
    return data


def pdf_available():
    return importlib.util.find_spec("pypdf") is not None


def ocr_engine():
    return shutil.which(os.getenv("LINK_NOTES_TESSERACT", "tesseract"))


def pdf_bytes(value):
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Upload a valid PDF up to 5 MB.") from None
    if not 8 < len(data) <= MAX_INPUT or not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
        raise ValueError("Upload a valid PDF up to 5 MB.")
    return data


def run_worker(operation, data, engine=None):
    args = [sys.executable, str(WORKER), operation]
    if engine:
        args.append(engine)
    inherited = {"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","TMPDIR","PYTHONPATH","TESSDATA_PREFIX","LANG"}
    env = {key:value for key,value in os.environ.items() if key.upper() in inherited}
    env.update(PYTHONIOENCODING="utf-8",PYTHONUTF8="1")
    if not WORKER_SLOTS.acquire(blocking=False):
        raise ValueError("File processing is busy. Try again shortly.")
    try:
        result = subprocess.run(args, input=data, capture_output=True, check=False, timeout=18, env=env)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("Processing exceeded its limits or the local worker could not start.") from None
    finally:
        WORKER_SLOTS.release()
    output_limit = 7_000_000 if operation == "photo" else 400_000 if operation.startswith("thumbnail:") else 250_000
    if result.returncode or len(result.stdout) > output_limit:
        raise ValueError("The file could not be processed safely.")
    try:
        value = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise ValueError("The file processor returned an invalid result.") from None
    if "error" in value:
        raise ValueError(value["error"])
    return value


def read_pdf(data):
    return run_worker("pdf", data)["pages"]


def read_screenshot(data, engine):
    return run_worker("ocr", data, engine)["text"]


def normalize_image(data, *, thumbnail_mime=None):
    operation = f"thumbnail:{thumbnail_mime}" if thumbnail_mime else "photo"
    result = run_worker(operation, data)
    return result["mime"], base64.b64decode(result["image"], validate=True)
