"""Compliance scan for the makerspace booking task repository.

Checks the shipped tree for secret shaped strings, real email
addresses, copyleft license mentions in the pinned dependency
set, banned punctuation, leftover fake trial artifacts, and
duplicate non-empty files. The scan is read only: the report goes
to stdout, and with --out-dir it is also written as
compliance_scan.txt inside that directory, so checkpoint runs can
point it at a temporary directory and leave the checkout byte
identical. Exit code is 0 only when every check is clean.
"""
import argparse
import hashlib
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SECRET_PATTERNS = [
    r"cph_[A-Za-z0-9_-]{12,}",
    r"ghp_[A-Za-z0-9]{20,}",
    "github" + r"_pat_",
    "-----BEGIN " + r"(OPENSSH|RSA|EC|PRIVATE) KEY-----",
    "sk" + r"-live",
    "sk" + r"-proj",
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_SUFFIXES = ("@example.invalid", "@users.noreply.github.com")
COPYLEFT = re.compile(r"\b(AGPL|LGPL|GPL|MPL|SSPL|RSAL)-?[0-9]")
BANNED_CHARS = {"\u2014": "em dash", "\u2013": "en dash",
                "\u2022": "unicode bullet", "\u2192": "unicode arrow"}
BOLD_LABEL = re.compile(r"^- \*\*[^*]+\*\*:", re.M)
FAKE_TRIAL_NAMES = {"model_trial.py"}
TRIAL_EVIDENCE_NAMES = {"model_trial_log.jsonl",
                        "model_trial_report.md", "trace.jsonl"}
TOKEN_EVIDENCE = re.compile(
    r'"input_tokens":\s*(\d+)|(\d+)`?\s+input tokens')
SKIP_DIRS = {".git", "__pycache__", ".venv", "staticfiles", ".ruff_cache"}
SKIP_FILES = {"SHA256SUMS", "compliance_scan.txt", "db.sqlite3",
              "test_db.sqlite3"}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".yml", ".yaml", ".json", ".sh",
                 ".html", ".sql", ".patch", ".lock", ".gitignore",
                 ".dockerignore", ""}


def iter_files(root):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.name in SKIP_FILES:
            continue
        yield path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--out-dir", default=None,
                        help="write compliance_scan.txt into this directory")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    self_path = Path(__file__).resolve()
    lines = []
    failures = 0

    def report(text):
        lines.append(text)

    report("scan date: " + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

    files = [p for p in iter_files(root) if p.resolve() != self_path]
    texts = {}
    for path in files:
        if path.suffix in TEXT_SUFFIXES or path.name in {"Dockerfile", "LICENSE"}:
            try:
                texts[path] = path.read_text(encoding="utf-8", errors="strict")
            except (UnicodeDecodeError, OSError):
                pass

    report("--- secret patterns (expect 0 hits) ---")
    hits = []
    for path, text in texts.items():
        for pattern in SECRET_PATTERNS:
            if re.search(pattern, text):
                hits.append(f"{path.relative_to(root)}: {pattern}")
    report("\n".join(hits) if hits else "0 hits")
    failures += len(hits)

    report("--- real email / personal data (expect only example.invalid fixtures) ---")
    hits = []
    for path, text in texts.items():
        for match in EMAIL.finditer(text):
            if not match.group(0).endswith(ALLOWED_EMAIL_SUFFIXES):
                hits.append(f"{path.relative_to(root)}: {match.group(0)}")
    report("\n".join(hits) if hits else "0 real addresses")
    failures += len(hits)

    report("--- copyleft license mentions in shipped deps (expect none) ---")
    hits = []
    for rel in ["workspace/requirements.txt", "workspace/requirements.lock",
                "audit/spdx_inventory.json"]:
        path = root / rel
        if path.exists() and COPYLEFT.search(path.read_text(encoding="utf-8")):
            hits.append(rel)
    report("\n".join(hits) if hits else "0 hits")
    failures += len(hits)

    report("--- banned punctuation (expect 0 hits) ---")
    hits = []
    for path, text in texts.items():
        for char, label in BANNED_CHARS.items():
            if char in text:
                hits.append(f"{path.relative_to(root)}: {label}")
        if BOLD_LABEL.search(text):
            hits.append(f"{path.relative_to(root)}: bold label bullet")
    report("\n".join(hits) if hits else "0 hits")
    failures += len(hits)

    report("--- fake trial artifacts (expect none) ---")
    hits = []
    for path in files:
        if path.name in FAKE_TRIAL_NAMES:
            hits.append(str(path.relative_to(root)))
        elif path.name in TRIAL_EVIDENCE_NAMES:
            # Real host written blind trial evidence carries API
            # metered non-zero token counts. A zero token
            # placeholder with the same name is a fake artifact.
            text = path.read_text(errors="ignore")
            metered = [int(a or b) for a, b in TOKEN_EVIDENCE.findall(text)]
            if not any(value > 0 for value in metered):
                hits.append(str(path.relative_to(root)))
    report("\n".join(hits) if hits else "0 hits")
    failures += len(hits)

    report("--- duplicate non-empty files (expect none) ---")
    by_hash = {}
    for path in files:
        data = path.read_bytes()
        if not data:
            continue
        by_hash.setdefault(hashlib.sha256(data).hexdigest(), []).append(
            str(path.relative_to(root)))
    hits = [", ".join(sorted(group)) for group in by_hash.values() if len(group) > 1]
    report("\n".join(hits) if hits else "0 hits")
    failures += len(hits)

    report("scan complete" if failures == 0 else f"scan FAILED: {failures} hits")
    output = "\n".join(lines) + "\n"
    sys.stdout.write(output)
    if args.out_dir:
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "compliance_scan.txt").write_text(output, encoding="utf-8")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
