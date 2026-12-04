"""Tracked-file hygiene and secret-scanning check for CI and pre-submission."""

import re
import subprocess
import sys

FORBIDDEN_PATH_PATTERNS = [
    re.compile(r"(^|/)\.env($|\.)(?!example$)"),
    re.compile(r"(^|/)\.venv/"),
    re.compile(r"(^|/)node_modules/"),
    re.compile(r"(^|/)\.next/"),
    re.compile(r"\.tsbuildinfo$"),
    re.compile(r"^benchmarks/reports/"),
    re.compile(r"(^|/)storage/"),
    re.compile(r"\.(db|sqlite|sqlite3)$"),
]

SECRET_VALUE_PATTERNS = [
    ("OpenAI-style key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("GitHub PAT", re.compile(r"ghp_[A-Za-z0-9]{30,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key Block", re.compile(r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY")),
]


def main() -> int:
    tracked = subprocess.check_output(["git", "ls-files"], text=True).splitlines()
    failures: list[str] = []

    for rel in tracked:
        for pat in FORBIDDEN_PATH_PATTERNS:
            if pat.search(rel):
                failures.append(f"Forbidden tracked path: {rel}")

        if rel.endswith((".py", ".ts", ".tsx", ".json", ".yml", ".yaml", ".md", ".example")):
            try:
                with open(rel, encoding="utf-8", errors="ignore") as fh:
                    content = fh.read()
            except OSError:
                continue
            for label, secret_re in SECRET_VALUE_PATTERNS:
                if secret_re.search(content):
                    failures.append(f"Potential {label} detected in {rel}")

    if failures:
        for f in failures:
            print(f"ERROR: {f}", file=sys.stderr)
        return 1

    print(f"Repository hygiene check passed ({len(tracked)} tracked files scanned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
