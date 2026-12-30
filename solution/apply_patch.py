"""Apply a unified diff using only the Python standard library.

The solution entrypoint runs in minimal containers where a patch
binary may not be installed. This applier handles the diffs shipped
in this repository: file creation, context hunks, and line counts.
Every hunk is checked against the current file before anything is
written, so a mismatched patch leaves the tree untouched."""
import re
import sys
from pathlib import Path

HUNK_HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_patch(text):
    """Split patch text into per file hunk lists."""
    files = []
    current = None
    hunk = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            current = {"old": None, "new": None, "hunks": []}
            files.append(current)
            hunk = None
        elif line.startswith("--- "):
            if current is None:
                current = {"old": None, "new": None, "hunks": []}
                files.append(current)
            current["old"] = line[4:].strip()
        elif line.startswith("+++ "):
            current["new"] = line[4:].strip()
        elif line.startswith("@@ "):
            match = HUNK_HEADER.match(line)
            if match is None or current is None:
                raise ValueError(f"unreadable hunk header: {line}")
            hunk = {
                "old_start": int(match.group(1)),
                "old_count": int(match.group(2) or 1),
                "new_start": int(match.group(3)),
                "new_count": int(match.group(4) or 1),
                "lines": [],
            }
            current["hunks"].append(hunk)
        elif hunk is not None and line[:1] in (" ", "+", "-", "\\"):
            hunk["lines"].append(line)
    return [entry for entry in files if entry["hunks"]]


def target_path(root, header):
    """Resolve a diff header path inside the target tree."""
    if header == "/dev/null":
        return None
    path = header
    if path.startswith(("a/", "b/")):
        path = path[2:]
    resolved = (root / path).resolve()
    if root.resolve() not in resolved.parents and resolved != root.resolve():
        raise ValueError(f"patch path escapes the target tree: {header}")
    return resolved


def apply_hunks(original_lines, hunks, label):
    """Return patched lines after checking every context line."""
    result = []
    cursor = 0
    for hunk in hunks:
        start = hunk["old_start"] - 1 if hunk["old_count"] else hunk["old_start"]
        if start < cursor:
            raise ValueError(f"{label}: hunks overlap or run backwards")
        result.extend(original_lines[cursor:start])
        cursor = start
        produced = 0
        consumed = 0
        for line in hunk["lines"]:
            marker, content = line[:1], line[1:]
            if marker == " ":
                if cursor >= len(original_lines) or original_lines[cursor] != content:
                    raise ValueError(f"{label}: context mismatch near {content!r}")
                result.append(content)
                cursor += 1
                consumed += 1
                produced += 1
            elif marker == "-":
                if cursor >= len(original_lines) or original_lines[cursor] != content:
                    raise ValueError(f"{label}: removal mismatch near {content!r}")
                cursor += 1
                consumed += 1
            elif marker == "+":
                result.append(content)
                produced += 1
        if consumed != hunk["old_count"] or produced != hunk["new_count"]:
            raise ValueError(f"{label}: hunk line counts do not add up")
    result.extend(original_lines[cursor:])
    return result


def apply_patch(root, patch_text):
    """Apply patch text under root and return the paths written."""
    root = Path(root)
    planned = []
    for entry in parse_patch(patch_text):
        old_path = target_path(root, entry["old"]) if entry["old"] else None
        new_path = target_path(root, entry["new"]) if entry["new"] else None
        destination = new_path or old_path
        if destination is None:
            raise ValueError("patch entry has no destination path")
        if old_path is not None and old_path.exists():
            original = old_path.read_text(encoding="utf-8").splitlines()
        elif old_path is None:
            original = []
        else:
            raise ValueError(f"patch source is missing: {entry['old']}")
        patched = apply_hunks(original, entry["hunks"], entry["new"] or entry["old"])
        planned.append((destination, "\n".join(patched) + "\n"))
    written = []
    for destination, text in planned:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")
        written.append(str(destination))
    return written


def main(argv):
    if len(argv) != 3:
        print("usage: apply_patch.py <target-dir> <patch-file>", file=sys.stderr)
        return 2
    root = Path(argv[1])
    patch_text = Path(argv[2]).read_text(encoding="utf-8")
    for path in apply_patch(root, patch_text):
        print(f"patching file {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
