"""Emit a sanitized image audit summary, including checks of archived layers."""
import argparse
import json
import re
import shutil
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath


SECRET = re.compile(
    rb"sb_(?:secret|publishable)_[A-Za-z0-9_-]{22,}"
    rb"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"
    rb"|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----\r?\n[A-Za-z0-9+/\r\n=]{64,}"
)

ORIGINAL_GROUPS = {
    ("CVE-2025-69720",): "libncursesw6 libtinfo6 ncurses-base ncurses-bin",
    ("CVE-2026-107494", "CVE-2026-124709"): "libssl3t64 openssl openssl-provider-legacy",
    ("CVE-2026-119373", "CVE-2026-119374", "CVE-2026-119379"): "libsqlite3-0",
    ("CVE-2026-124851",): "libzstd1",
    ("CVE-2026-136270",): "libc-bin libc6",
    ("CVE-2026-16742",): "libsystemd0 libudev1",
    ("CVE-2026-54369",): "libacl1",
    ("CVE-2026-76642", "CVE-2026-78408", "CVE-2026-78409", "CVE-2026-78410"):
        "bsdutils libblkid1 liblastlog2-2 libmount1 libsmartcols1 libuuid1 login mount util-linux",
    ("CVE-2026-9538",): "perl-base",
}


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


def main(archive, report, *, compare_original=False, retain=None):
    layers, layer_findings = scan_layers(archive)
    results = json.loads(report.read_text(encoding="utf-8")).get("Results") or []
    coverage = {result.get("Class") for result in results}
    if not {"os-pkgs", "lang-pkgs"} <= coverage:
        raise SystemExit("Trivy did not report both OS and language package coverage.")
    by_severity = Counter()
    severe_issues = set()
    observed = set()
    secrets = 0
    for result in results:
        secrets += len(result.get("Secrets") or [])
        for issue in result.get("Vulnerabilities") or []:
            severity = issue.get("Severity", "UNKNOWN")
            by_severity[severity] += 1
            identifier = issue.get("VulnerabilityID", "")
            observed.add((identifier, issue.get("PkgName", "")))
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
    if compare_original:
        baseline = {(cve, package) for cves, packages in ORIGINAL_GROUPS.items()
                    for cve in cves for package in packages.split()}
        severe = {(cve, package) for cve, package, _, _ in severe_issues}
        print(f"Original {len(baseline)} advisory/package pairs: {len(baseline & severe)} still HIGH/CRITICAL, "
              f"{len((baseline & observed) - severe)} reported at lower severity, {len(baseline - observed)} absent.")
        print(f"HIGH/CRITICAL advisory/package pairs outside the baseline: {len(severe - baseline)}.")
    if retain and not secrets and not layer_findings:
        with report.open("rb") as raw:
            if contains_secret(raw):
                raise SystemExit("Raw audit report contains potential credentials and was withheld.")
        shutil.copyfile(report, retain)
        print("Unmodified Trivy JSON retained after the credential checks.")
    if secrets or layer_findings or by_severity["HIGH"] or by_severity["CRITICAL"]:
        raise SystemExit("Image audit flagged credentials, private files, or a HIGH/CRITICAL vulnerability.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--compare-original", action="store_true")
    parser.add_argument("--retain", type=Path)
    main(**vars(parser.parse_args()))
