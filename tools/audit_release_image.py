"""Emit a sanitized image audit summary, including checks of archived layers."""
import json
import re
import sys
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath


SECRET = re.compile(
    rb"sb_(?:secret|publishable)_[A-Za-z0-9_-]{22,}"
    rb"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"
    rb"|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----\r?\n[A-Za-z0-9+/\r\n=]{64,}"
)


def contains_secret(stream):
    previous = b""
    for data in iter(lambda: stream.read(1024 * 1024), b""):
        if SECRET.search(previous + data):
            return True
        previous = data[-8192:]
    return False


def scan_layers(archive):
    findings = 0
    with tarfile.open(archive, "r:") as image:
        manifest = json.load(image.extractfile("manifest.json"))
        assert len(manifest) == 1, "Expected a single release image"
        entry = manifest[0]
        with image.extractfile(entry["Config"]) as config:
            findings += contains_secret(config)
        for layer in entry["Layers"]:
            with image.extractfile(layer) as raw, tarfile.open(fileobj=raw, mode="r|*") as layer_files:
                for member in layer_files:
                    if not member.isfile():
                        continue
                    path = PurePosixPath(member.name.lstrip("./"))
                    if path.parts[:2] == ("srv", "link-notes") and (
                        path.name.startswith(".env")
                        or path.suffix in {".crt", ".cer", ".key", ".pem", ".sqlite", ".sqlite3"}
                        or any(part in {".git", "node_modules", ".next", ".vendor"} for part in path.parts)
                    ):
                        findings += 1
                    with layer_files.extractfile(member) as stream:
                        findings += contains_secret(stream)
    return len(entry["Layers"]), findings


def main(archive, report):
    layers, layer_findings = scan_layers(archive)
    results = json.loads(report.read_text(encoding="utf-8")).get("Results") or []
    coverage = {result.get("Class") for result in results}
    if not {"os-pkgs", "lang-pkgs"} <= coverage:
        raise SystemExit("Trivy did not report both OS and language package coverage.")
    by_severity = Counter()
    severe_issues = set()
    secrets = 0
    for result in results:
        secrets += len(result.get("Secrets") or [])
        for issue in result.get("Vulnerabilities") or []:
            severity = issue.get("Severity", "UNKNOWN")
            by_severity[severity] += 1
            identifier = issue.get("VulnerabilityID", "")
            if severity in {"HIGH", "CRITICAL"} and re.fullmatch(r"[A-Za-z0-9-]{1,50}", identifier):
                package, installed, fixed = (
                    value if re.fullmatch(r"[A-Za-z0-9_.:+~,-]{1,110}", value) else "unreported"
                    for value in (issue.get(field) or "" for field in ("PkgName","InstalledVersion","FixedVersion"))
                )
                severe_issues.add((identifier,package,installed,fixed))
    print(f"Scanned {layers} archived layers and image configuration.")
    print(f"Credential or private-file findings: Trivy={secrets}; layer check={layer_findings}.")
    print("OS and runtime dependency vulnerabilities: " + (", ".join(f"{k}={v}" for k,v in sorted(by_severity.items())) or "none reported"))
    for identifier, package, installed, fixed in sorted(severe_issues):
        print(f"HIGH/CRITICAL {identifier}: {package} {installed}; fix: {fixed}")
    if secrets or layer_findings or by_severity["HIGH"] or by_severity["CRITICAL"]:
        raise SystemExit("Image audit flagged credentials, private files, or a HIGH/CRITICAL vulnerability.")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
