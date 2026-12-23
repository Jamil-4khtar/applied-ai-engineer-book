#!/usr/bin/env python3
"""Cross-platform PDF page-number extractor (Linux & macOS) using pypdf."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from pypdf import PdfReader
except ImportError:
    print("Missing dependency: pypdf. Install with: pip3 install -r requirements.txt", file=sys.stderr)
    sys.exit(2)


NEEDLES: List[Tuple[str, str]] = [
    ("ch00", "most developers fail"),
    ("ch01", "language bridge: typescript, zod"),
    ("ch01_s1", "typescript & zod: checking data at runtime"),
    ("ch01_s2", "python & pydantic: translating your js brain"),
    ("ch01_s3", "streaming fastapi & node http (sse)"),
    ("ch02", "llm foundations: tokens, structured"),
    ("ch02_s1", "tokens, cost math & your first raw chat call"),
    ("ch02_s2", "structured json outputs & safe parsing"),
    ("ch02_s3", "the raw tool-calling loop"),
    ("ch03", "production rag: embeddings, vector"),
    ("ch03_s1", "sqlite primer, chunking & embeddings"),
    ("ch03_s2", "raw vector search (cosine similarity)"),
    ("ch03_s3", "hybrid search (fts5 + vectors) & citations"),
    ("ch04", "agents & mcp: workflows, memory"),
    ("ch04_s1", "workflows vs. agents & safety guardrails"),
    ("ch04_s2", "stateful agent memory in sqlite"),
    ("ch04_s3", "custom mcp server over stdio"),
    ("ch05", "production evals: tracing, llm"),
    ("ch05_s1", "request tracing in sqlite"),
    ("ch05_s2", "golden test set & automated llm judge"),
    ("ch05_s3", "cost guardrails, budgets & timeouts"),
    ("ch06", "capstone project: ship your full-stack"),
    ("ch06_s1", "react streaming ui & citation chips"),
    ("ch06_s2", "public eval benchmark table & portfolio proof"),
    ("ch06_s3", "security, deployment & ship checklist"),
    ("app_a", "a.1 js/ts + zod"),
    ("app_b", "b.0 phase 0 solutions"),
]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).lower()


def render_previews(pdf_path: Path, out_dir: Path, pages: List[int]) -> None:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        print("INFO: pdftoppm not found; skipping PNG previews (PDF sync still succeeded).")
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    for page_num in pages:
        prefix = out_dir / f"page_{page_num}"
        subprocess.run(
            [pdftoppm, "-png", "-r", "120", "-f", str(page_num), "-l", str(page_num), "-singlefile", str(pdf_path), str(prefix)],
            check=True,
        )


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: inspect_pdf.py <pdf_path> [render_out_dir page1 page2 ...]", file=sys.stderr)
        sys.exit(2)

    pdf_path = Path(sys.argv[1])
    reader = PdfReader(str(pdf_path))
    count = len(reader.pages)
    print(f"TOTAL_PAGES={count}")

    page_texts: List[str] = [norm(p.extract_text() or "") for p in reader.pages]
    for i in range(min(6, count)):
        print(f"PAGE {i + 1}: {page_texts[i][:110]}")

    start_idx = 3
    for i in range(2, count):
        if "most developers fail" in page_texts[i]:
            start_idx = i
            break
    print(f"BODY_START_PAGE={start_idx + 1}")

    found: Dict[str, int] = {}
    for i in range(start_idx, count):
        txt = page_texts[i]
        for key, needle in NEEDLES:
            if key not in found and needle in txt:
                found[key] = i + 1

    ordered = {key: found[key] for key, _ in NEEDLES if key in found}
    print("JSON_START")
    print(json.dumps(ordered, indent=2))
    print("JSON_END")

    missing = [key for key, _ in NEEDLES if key not in found]
    if missing:
        print(f"WARNING: Missing TOC anchors: {missing}", file=sys.stderr)

    if len(sys.argv) >= 4:
        out_dir = Path(sys.argv[2])
        pages: List[int] = []
        for raw in sys.argv[3:]:
            try:
                pnum = int(raw)
            except ValueError:
                continue
            if 1 <= pnum <= count:
                pages.append(pnum)
        if pages:
            render_previews(pdf_path, out_dir, pages)


if __name__ == "__main__":
    main()
