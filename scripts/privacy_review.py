"""Residual publication scan. Prints locations and counts, never matched values."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", ".venv", "node_modules", "dist", "__pycache__", ".pytest_cache", ".sf", ".sfdx", "private"}
SUFFIXES = {".py", ".jsx", ".js", ".json", ".md", ".sql", ".xml", ".css", ".html", ".txt"}
EMAIL = re.compile(r"\b[A-Z0-9._%+\-]+@([A-Z0-9.\-]+\.[A-Z]{2,})\b", re.I)
SECRET = re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|password|secret|webhook_url)[ \t]*[=:][ \t]*['\"]?([A-Za-z0-9+/=_\-]{16,})")
ORG_ID = re.compile(r"\b(?:00D|005)[A-Za-z0-9]{12}(?:[A-Za-z0-9]{3})?\b")


def scan() -> dict[str, dict[str, int]]:
    findings: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() not in SUFFIXES and path.name != ".env.example":
            continue
        if path.stat().st_size > 2_000_000:
            continue
        value = path.read_text(encoding="utf-8", errors="replace")
        name = path.relative_to(ROOT).as_posix()
        for match in EMAIL.finditer(value):
            if match.group(1).lower() not in {"example.com", "example.org", "example.net", "outside.test"}:
                findings[name]["nonexample_email"] += 1
        findings[name]["secret_pattern"] += len(SECRET.findall(value))
        findings[name]["salesforce_id_pattern"] += len(ORG_ID.findall(value))
    return {name: {kind: count for kind, count in kinds.items() if count} for name, kinds in findings.items() if any(kinds.values())}


def main() -> None:
    findings = scan()
    if findings:
        for name, kinds in sorted(findings.items()):
            print(name, kinds)
        raise SystemExit(1)
    print("No nonexample emails, credential-like assignments, or Salesforce ID patterns in publication candidates.")


if __name__ == "__main__":
    main()
