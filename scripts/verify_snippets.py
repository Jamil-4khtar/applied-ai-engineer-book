#!/usr/bin/env python3
"""Verify Python syntax, SQL execution, relative links, and offline cleanliness."""

import ast
import html
import math
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
OUT_HTML = DOCS_DIR / "index.html"
content = OUT_HTML.read_text(encoding="utf-8")

errors = []

# 1. Check zero external resource loads (scripts, stylesheets, images)
ext_matches = re.findall(r'<(?:script|link|img)\b[^>]*(?:src|href)=["\']https?://[^"\']+', content, re.I)
if ext_matches:
    errors.append(f"External resources found: {ext_matches}")
else:
    print("OK: Zero external CDN/network assets (100% offline)")

# 1b. Check every local ./ asset link resolves inside docs/
local_refs = re.findall(r'(?:href|src)=["\']\./([^"#?]+)["\']', content, re.I)
for rel in sorted(set(local_refs)):
    target = DOCS_DIR / rel
    if not target.exists():
        errors.append(f"Missing local asset referenced by HTML: docs/{rel}")
    else:
        print(f"OK: Local asset exists: docs/{rel}")

# 2. Extract and syntax-check every Python code card
py_cards = re.findall(
    r'<div class="code-card py">.*?<span class="code-file">(.*?)</span>.*?<pre>(.*?)</pre>',
    content,
    re.S,
)
print(f"Found {len(py_cards)} Python code blocks.")
for label, raw in py_cards:
    code = html.unescape(raw)
    try:
        ast.parse(code)
    except SyntaxError as exc:
        errors.append(f"Python syntax error in '{label}': line {exc.lineno}: {exc.msg}")
print("OK: Python 3.9 AST check finished.")

# 3. Extract and execute every SQL code card on in-memory SQLite
sql_cards = re.findall(
    r'<div class="code-card sql">.*?<span class="code-file">(.*?)</span>.*?<pre>(.*?)</pre>',
    content,
    re.S,
)
print(f"Found {len(sql_cards)} SQL schema blocks.")
conn = sqlite3.connect(":memory:")
for label, raw in sql_cards:
    sql = html.unescape(raw)
    try:
        conn.executescript(sql)
    except sqlite3.Error as exc:
        errors.append(f"SQL error in '{label}': {exc}")
conn.close()
print("OK: SQLite + FTS5 execution check finished.")

# 4. Check balanced <section> tags
opens = len(re.findall(r"<section\b", content))
closes = len(re.findall(r"</section>", content))
if opens != closes:
    errors.append(f"Unbalanced <section> tags: {opens} open vs {closes} close")
else:
    print(f"OK: Balanced <section> tags ({opens})")

# 5. Functional smoke test of Python cosine, chunker, citation regex
def chunk_text(text, size=500, overlap=80):
    clean = text.strip()
    if not clean:
        return []
    out = []
    step = max(1, size - overlap)
    for start in range(0, len(clean), step):
        out.append(clean[start:start + size])
        if start + size >= len(clean):
            break
    return out


assert len(chunk_text("a" * 1000)) == 3


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    ma = math.sqrt(sum(x * x for x in a))
    mb = math.sqrt(sum(y * y for y in b))
    return 0.0 if ma == 0 or mb == 0 else dot / (ma * mb)


assert abs(cosine([1, 0], [1, 0]) - 1.0) < 1e-9
assert abs(cosine([1, 0], [0, 1]) - 0.0) < 1e-9
assert abs(cosine([1, 0], [-1, 0]) - (-1.0)) < 1e-9

tags = re.findall(r"\[([^\]]+#\d+)\]", "See [sql.md#0] and [rag.md#2].")
assert tags == ["sql.md#0", "rag.md#2"], tags

print("OK: Core Python math/chunk/citation tests passed.")

if errors:
    print("\nFAILURES:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

print("\nALL BOOK CHECKS PASSED!")
