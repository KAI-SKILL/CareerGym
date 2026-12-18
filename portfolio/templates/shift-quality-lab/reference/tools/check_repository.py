"""Local teaching scanner: inspect tracked working files AND staged blobs, including ignored tracked files.

This is deliberately a narrow allowlist-free pattern check, not a credential audit
of git history, not a guarantee that all secrets or personal data can be found.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

# Build the fake exercise marker so this source is not itself a positive example.
FAKE_MARKER = "FAKE_" + "SECRET_FOR_TRAINING="
PATTERNS = [
    ("FAKE_TRAINING_SECRET", re.compile(re.escape(FAKE_MARKER))),
    ("GITHUB_TOKEN_SHAPE", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("PERSONAL_ABSOLUTE_PATH", re.compile(r"(?:/" + "Users/|/" + r"home/[^/\s]+/|[A-Za-z]:\\" + r"Users\\)")),
]


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=15)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip() or "git failed")
    return result.stdout


def scan_repository(root):
    root = Path(root).resolve()
    tracked = git(root, "ls-files", "-z").decode("utf-8").split("\0")
    findings = []
    scanned = set()
    for name in filter(None, tracked):
        for origin in ("working-tree", "index"):
            try:
                raw = (root / name).read_bytes() if origin == "working-tree" else git(root, "show", ":" + name)
            except (OSError, RuntimeError):
                continue  # deleted working file has no current content; index is still examined
            scanned.add((origin, name))
            text = raw.decode("utf-8", "replace")
            for code, pattern in PATTERNS:
                if pattern.search(text):
                    findings.append({"origin": origin, "file": name, "code": code})
    # Deliberately report paths/codes, never print matching content or a real credential.
    return {"scope": "tracked working tree and staged index only", "scanned_blobs": len(scanned), "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        result = scan_repository(args.repo)
    except RuntimeError as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
