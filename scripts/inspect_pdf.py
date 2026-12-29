#!/usr/bin/env python3
"""Cross-platform PDF page-number extractor (Linux & macOS) using pypdf."""

import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Dict, List, Tuple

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
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = cleaned.replace("\u2019", "'").replace("\u2018", "'").replace("\u00ad", "")
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def render_previews(pdf_path: Path, out_dir: Path, pages: List[int]) -> None:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        print("INFO: pdftoppm not found; skipping PNG previews (PDF sync still succeeded).")
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    for page_num in pages:
        prefix = out_dir / f"page_{page_num}"
        subprocess.run(
            [
                pdftoppm,
                "-png",
                "-r",
                "120",
                "-f",
                str(page_num),
                "-l",
                str(page_num),
                "-singlefile",
                str(pdf_path),
                str(prefix),
            ],
            check=True,
        )


def parse_args(argv: List[str]) -> Tuple[bool, List[str]]:
    strict = False
    rest: List[str] = []
    for arg in argv:
        if arg == "--strict":
            strict = True
        else:
            rest.append(arg)
    return strict, rest


def main() -> None:
    strict, args = parse_args(sys.argv[1:])
    if not args:
        print(
            "Usage: inspect_pdf.py [--strict] <pdf_path> [render_out_dir page1 page2 ...]",
            file=sys.stderr,
        )
        sys.exit(2)

    pdf_path = Path(args[0])
    if not pdf_path.is_file():
        print(f"PDF file not found: {pdf_path}", file=sys.stderr)
        sys.exit(2)

    reader = PdfReader(str(pdf_path))
    count = len(reader.pages)
    if count == 0:
        print(f"PDF has 0 pages: {pdf_path}", file=sys.stderr)
        sys.exit(1)

    print(f"TOTAL_PAGES={count}")
    page_texts: List[str] = [norm(p.extract_text() or "") for p in reader.pages]
    for i in range(min(6, count)):
        print(f"PAGE {i + 1}: {page_texts[i][:110]}")

    start_idx = None
    for i in range(count):
        if "table of contents" in page_texts[i]:
            continue
        if "most developers fail" in page_texts[i]:
            start_idx = i
            break
    if start_idx is None:
        start_idx = min(3, count - 1)
        print(
            f"WARNING: Could not detect Chapter 0 start ('most developers fail'); defaulting to page {start_idx + 1}.",
            file=sys.stderr,
        )
    print(f"BODY_START_PAGE={start_idx + 1}")

    # Match needles monotonically in document order so earlier cross-references cannot steal anchors.
    found: Dict[str, int] = {}
    search_from = start_idx
    for key, needle in NEEDLES:
        norm_needle = norm(needle)
        for i in range(search_from, count):
            if norm_needle in page_texts[i]:
                found[key] = i + 1
                search_from = i
                break

    ordered = {key: found[key] for key, _ in NEEDLES if key in found}
    print("JSON_START")
    print(json.dumps(ordered, indent=2))
    print("JSON_END")

    missing = [key for key, _ in NEEDLES if key not in found]
    if missing:
        print(f"WARNING: Missing TOC anchors: {missing}", file=sys.stderr)

    sparse_pages = [
        (i + 1, len(page_texts[i]))
        for i in range(1, count)
        if len(page_texts[i]) < 200
    ]
    if sparse_pages:
        summary = ", ".join(f"p{p} ({n} chars)" for p, n in sparse_pages)
        print(f"WARNING: Sparse/near-empty page(s) (<200 chars): {summary}", file=sys.stderr)

    if len(args) == 2:
        print("WARNING: render_out_dir provided without page numbers; skipping previews.", file=sys.stderr)
    elif len(args) >= 3:
        out_dir = Path(args[1])
        pages: List[int] = []
        seen = set()
        for raw in args[2:]:
            try:
                pnum = int(raw)
            except ValueError:
                print(f"WARNING: Ignoring invalid page number: {raw!r}", file=sys.stderr)
                continue
            if 1 <= pnum <= count:
                if pnum not in seen:
                    seen.add(pnum)
                    pages.append(pnum)
            else:
                print(f"WARNING: Page {pnum} out of range (1..{count}); skipping.", file=sys.stderr)
        if pages:
            render_previews(pdf_path, out_dir, pages)

    if strict and missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
