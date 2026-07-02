"""Project-specific CounselBridge policy checks."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ACTIVE_PATHS = [ROOT / "backend" / "main.py", ROOT / "backend" / "tests", ROOT / "frontend" / "src", ROOT / "docs"]
FORBIDDEN = {
    "sqlite": re.compile(r"\bsqlite\b", re.IGNORECASE),
    "hardcoded_openai_key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "unscoped_document_query": re.compile(r"documents\.values\(\)(?![\s\S]{0,180}(org_id|matter_id))"),
    "critical_todo": re.compile(r"\b(TODO|NotImplemented)\b"),
}


def iter_files():
    for path in ACTIVE_PATHS:
        if path.is_file():
            yield path
        elif path.exists():
            yield from (p for p in path.rglob("*") if p.is_file() and p.suffix in {".py", ".ts", ".tsx", ".md"})


def main() -> int:
    findings: list[str] = []
    for path in iter_files():
        text = path.read_text(errors="ignore")
        for name, pattern in FORBIDDEN.items():
            if pattern.search(text):
                findings.append(f"{path.relative_to(ROOT)}: {name}")
    if findings:
        print("Policy check failed:")
        for finding in findings:
            print(f"- {finding}")
        return 1
    print("Policy check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
