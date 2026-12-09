"""Run the browser workflow against a disposable loopback server."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from pdf_fixture import sample_pdf


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as temp, socket.socket() as listener:
        extension_test = os.getenv("CLEO_TEST_EXTENSION") == "1"
        listener.bind(("127.0.0.1", 8000 if extension_test else 0))
        port = listener.getsockname()[1]
        listener.close()
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "LINK_NOTES_TEST_URL": base,
               "LINK_NOTES_DB": str(Path(temp) / "browser.db"), "LINK_NOTES_METADATA": "0"}
        fixture = Path(temp) / "field-guide.pdf"
        fixture.write_bytes(sample_pdf())
        env["CLEO_TEST_PDF_FIXTURE"] = str(fixture)
        command = [sys.executable, "-m", "uvicorn", "app:app", "--port", str(port), "--log-level", "warning"]
        server = subprocess.Popen(command, cwd=root, env=env)
        try:
            for _ in range(60):
                if server.poll() is not None:
                    raise RuntimeError("Test server exited during startup.")
                try:
                    with urllib.request.urlopen(base, timeout=1):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Test server did not start.")
            test = "tests/extension.cjs" if extension_test else "tests/browser.cjs"
            return subprocess.call([shutil.which("node") or "node", test], cwd=root, env=env)
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
