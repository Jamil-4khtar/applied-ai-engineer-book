#!/usr/bin/env python3
"""Verify offline cleanliness, HTML structure, Python 3.9+ AST, SQLite/FTS5, and TOC integrity."""

import ast
import contextlib
import html
import json
import math
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
OUT_HTML = DOCS_DIR / "index.html"
TOC_PAGES_FILE = ROOT / "src" / "toc_pages.json"

EXTERNAL_RESOURCE_TAGS = {
    "script": ("src",),
    "link": ("href",),
    "img": ("src", "srcset"),
    "iframe": ("src",),
    "source": ("src", "srcset"),
    "video": ("src", "poster"),
    "audio": ("src",),
    "embed": ("src",),
    "object": ("data",),
    "form": ("action",),
    "image": ("href", "xlink:href"),
    "use": ("href", "xlink:href"),
}
TRACKED_BALANCE_TAGS = {
    "section",
    "div",
    "main",
    "header",
    "nav",
    "table",
    "thead",
    "tbody",
    "tr",
    "ul",
    "ol",
    "pre",
    "figure",
    "svg",
}
PY310_TYPING_NAMES = {
    "ParamSpec",
    "ParamSpecArgs",
    "ParamSpecKwargs",
    "TypeGuard",
    "Concatenate",
    "TypeAlias",
    "Self",
    "NotRequired",
    "Required",
    "Unpack",
    "TypeVarTuple",
    "assert_never",
    "LiteralString",
}


class BookHTMLParser(HTMLParser):
    """Single-pass HTML parser for code cards, IDs, links, external assets, and tag balance."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.external_resources: List[str] = []
        self.local_refs: List[str] = []
        self.ids: List[str] = []
        self.hash_links: List[str] = []
        self.styles: List[str] = []
        self.scripts: List[str] = []
        self.tag_stack: List[str] = []
        self.balance_errors: List[str] = []
        self.toc_placeholder_dashes = 0

        self.code_cards: List[Tuple[Set[str], str, str]] = []
        self._in_style = False
        self._in_script = False
        self._style_buf: List[str] = []
        self._script_buf: List[str] = []
        self._card_stack: List[Dict[str, object]] = []
        self._in_code_file = False
        self._in_pre = False
        self._in_toc_pg = False
        self._toc_pg_buf: List[str] = []

    def _current_card(self) -> Optional[Dict[str, object]]:
        return self._card_stack[-1] if self._card_stack else None

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map: Dict[str, str] = {}
        for k, v in attrs:
            if k:
                attr_map[k.lower()] = "" if v is None else html.unescape(v)

        if t in TRACKED_BALANCE_TAGS:
            self.tag_stack.append(t)

        el_id = attr_map.get("id")
        if el_id:
            self.ids.append(el_id)

        classes = set(attr_map.get("class", "").split())

        if t == "a":
            href = attr_map.get("href", "")
            if href.startswith("#"):
                self.hash_links.append(href[1:])
            elif href.startswith("./"):
                self.local_refs.append(href)
        else:
            for attr_name in EXTERNAL_RESOURCE_TAGS.get(t, ()):
                val = attr_map.get(attr_name, "").strip()
                if not val:
                    continue
                candidates = [part.strip().split()[0] for part in val.split(",") if part.strip()] if attr_name == "srcset" else [val]
                for cand in candidates:
                    low = cand.lower()
                    if low.startswith("http://") or low.startswith("https://") or low.startswith("//"):
                        self.external_resources.append(f"<{t} {attr_name}=\"{cand}\">")
                    elif cand.startswith("./"):
                        self.local_refs.append(cand)

        inline_style = attr_map.get("style", "")
        if inline_style:
            self.styles.append(inline_style)

        if t == "style":
            self._in_style = True
            self._style_buf = []
        elif t == "script":
            self._in_script = True
            self._script_buf = []

        if t == "div":
            if self._card_stack:
                self._card_stack[-1]["depth"] = int(self._card_stack[-1]["depth"]) + 1
            elif "code-card" in classes:
                self._card_stack.append({"classes": classes, "label": [], "code": [], "depth": 1})

        if self._card_stack:
            if t == "span" and "code-file" in classes:
                self._in_code_file = True
            elif t == "pre":
                self._in_pre = True

        if t == "span" and "toc-pg" in classes:
            self._in_toc_pg = True
            self._toc_pg_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "style" and self._in_style:
            self.styles.append("".join(self._style_buf))
            self._in_style = False
        elif t == "script" and self._in_script:
            self.scripts.append("".join(self._script_buf))
            self._in_script = False

        if t == "span" and self._in_code_file:
            self._in_code_file = False
        if t == "pre" and self._in_pre:
            self._in_pre = False
        if t == "span" and self._in_toc_pg:
            txt = html.unescape("".join(self._toc_pg_buf)).strip()
            if txt in ("—", "-", ""):
                self.toc_placeholder_dashes += 1
            self._in_toc_pg = False

        if t == "div" and self._card_stack:
            card = self._card_stack[-1]
            card["depth"] = int(card["depth"]) - 1
            if int(card["depth"]) == 0:
                self._card_stack.pop()
                classes = card["classes"]
                label = html.unescape("".join(card["label"])).strip()
                code = html.unescape("".join(card["code"]))
                self.code_cards.append((classes, label, code))

        if t in TRACKED_BALANCE_TAGS:
            if not self.tag_stack:
                self.balance_errors.append(f"Unexpected closing </{t}> with empty stack")
            elif self.tag_stack[-1] == t:
                self.tag_stack.pop()
            elif t in self.tag_stack:
                idx = len(self.tag_stack) - 1 - self.tag_stack[::-1].index(t)
                unclosed = self.tag_stack[idx + 1:]
                self.balance_errors.append(f"Mismatched </{t}> (unclosed inside: {unclosed})")
                del self.tag_stack[idx:]
            else:
                self.balance_errors.append(f"Unmatched closing </{t}> (top of stack: <{self.tag_stack[-1]}>)")

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._style_buf.append(data)
        if self._in_script:
            self._script_buf.append(data)
        card = self._current_card()
        if card:
            if self._in_code_file:
                card["label"].append(data)
            if self._in_pre:
                card["code"].append(data)
        if self._in_toc_pg:
            self._toc_pg_buf.append(data)

    def handle_entityref(self, name: str) -> None:
        text = f"&{name};"
        self.handle_data(text)

    def handle_charref(self, name: str) -> None:
        text = f"&#{name};"
        self.handle_data(text)


def check_python_39_compat(code: str, label: str) -> List[str]:
    issues: List[str] = []
    try:
        tree = ast.parse(code, feature_version=(3, 9))
    except SyntaxError as exc:
        issues.append(f"Python 3.9 syntax error in '{label}': line {exc.lineno}: {exc.msg}")
        return issues

    has_future_annotations = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in ast.walk(tree)
    )

    if not has_future_annotations:
        annotation_roots: List[ast.AST] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign) and node.annotation is not None:
                annotation_roots.append(node.annotation)
            elif isinstance(node, ast.arg) and node.annotation is not None:
                annotation_roots.append(node.annotation)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
                annotation_roots.append(node.returns)
        reported_lines: Set[int] = set()
        for root in annotation_roots:
            for sub in ast.walk(root):
                if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr):
                    if sub.lineno not in reported_lines:
                        reported_lines.add(sub.lineno)
                        issues.append(
                            f"Python 3.10+ union type syntax in '{label}' line {sub.lineno} "
                            "(use Optional/Union from typing or add 'from __future__ import annotations')"
                        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "zip":
            if any(kw.arg == "strict" for kw in node.keywords):
                issues.append(f"Python 3.10+ zip(..., strict=...) in '{label}' line {node.lineno}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "tomllib":
                    issues.append(f"Python 3.11+ stdlib import 'tomllib' in '{label}' line {node.lineno}")
        elif isinstance(node, ast.ImportFrom):
            if node.module == "tomllib":
                issues.append(f"Python 3.11+ stdlib import 'tomllib' in '{label}' line {node.lineno}")
            elif node.module == "typing":
                for alias in node.names:
                    if alias.name in PY310_TYPING_NAMES:
                        issues.append(f"Python 3.10+ typing.{alias.name} in '{label}' line {node.lineno}")
            elif node.module == "enum":
                for alias in node.names:
                    if alias.name == "StrEnum":
                        issues.append(f"Python 3.11+ enum.StrEnum in '{label}' line {node.lineno}")

    return issues


def check_css_external_urls(styles: List[str]) -> List[str]:
    hits: List[str] = []
    for css in styles:
        for m in re.finditer(r"url\(\s*[\"']?(https?://[^\"')\s]+|//[^\"')\s]+)", css, re.I):
            hits.append(f"CSS url({m.group(1)})")
        for m in re.finditer(r"@import\s+[\"'](https?://[^\"']+|//[^\"']+)", css, re.I):
            hits.append(f"CSS @import {m.group(1)}")
    return hits


def check_inline_js_syntax(scripts: List[str]) -> List[str]:
    node = shutil.which("node")
    if not node or not scripts:
        return []
    issues: List[str] = []
    for idx, js in enumerate(scripts, 1):
        if not js.strip():
            continue
        tmp_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(js)
                tmp_path = Path(tf.name)
            res = subprocess.run([node, "--check", str(tmp_path)], capture_output=True, text=True)
            if res.returncode != 0:
                detail = (res.stderr or res.stdout).strip().splitlines()
                issues.append(f"Inline <script> #{idx} JS syntax error: {detail[0] if detail else 'check failed'}")
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
    return issues


def run_smoke_tests() -> None:
    def chunk_text(text: str, size: int = 500, overlap: int = 80) -> List[str]:
        clean = text.strip()
        if not clean:
            return []
        out: List[str] = []
        step = max(1, size - overlap)
        for start in range(0, len(clean), step):
            out.append(clean[start:start + size])
            if start + size >= len(clean):
                break
        return out

    assert chunk_text("") == []
    assert chunk_text("   ") == []
    assert len(chunk_text("a" * 1000)) == 3
    assert len(chunk_text("abcd", size=2, overlap=5)) == 3

    def cosine(a: List[float], b: List[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        ma = math.sqrt(sum(x * x for x in a))
        mb = math.sqrt(sum(y * y for y in b))
        return 0.0 if ma == 0 or mb == 0 else dot / (ma * mb)

    assert abs(cosine([1, 0], [1, 0]) - 1.0) < 1e-9
    assert abs(cosine([1, 0], [0, 1]) - 0.0) < 1e-9
    assert abs(cosine([1, 0], [-1, 0]) - (-1.0)) < 1e-9
    assert cosine([0, 0], [1, 0]) == 0.0

    tags = re.findall(r"\[([^\]]+#\d+)\]", "See [sql.md#0] and [rag.md#2].")
    assert tags == ["sql.md#0", "rag.md#2"], tags


def main() -> None:
    if not OUT_HTML.exists():
        print(f"Missing {OUT_HTML}. Run: python3 scripts/build.py", file=sys.stderr)
        sys.exit(2)

    content = OUT_HTML.read_text(encoding="utf-8")
    parser = BookHTMLParser()
    parser.feed(content)
    parser.close()

    errors: List[str] = []

    # 1. Offline cleanliness (HTML resource tags + CSS url()/@import)
    ext_hits = parser.external_resources + check_css_external_urls(parser.styles)
    if ext_hits:
        errors.append(f"External resources found: {ext_hits}")
    else:
        print("OK: Zero external CDN/network assets (100% offline)")

    # 1b. Local ./ asset links resolve strictly inside docs/
    docs_root = DOCS_DIR.resolve()
    local_errors = 0
    checked_local: Set[str] = set()
    for raw_ref in parser.local_refs:
        rel = unquote(raw_ref[2:].split("#", 1)[0].split("?", 1)[0])
        if not rel or rel in checked_local:
            continue
        checked_local.add(rel)
        target = (DOCS_DIR / rel).resolve()
        try:
            target.relative_to(docs_root)
        except ValueError:
            errors.append(f"Local asset escapes docs/: {raw_ref}")
            local_errors += 1
            continue
        if not target.exists():
            errors.append(f"Missing local asset referenced by HTML: docs/{rel}")
            local_errors += 1
        else:
            print(f"OK: Local asset exists: docs/{rel}")

    # 2. Structural HTML checks (tag balance, IDs, internal links, TOC placeholders)
    balance_issues = list(parser.balance_errors)
    if parser.tag_stack:
        balance_issues.append(f"Unclosed HTML tags at EOF: {parser.tag_stack}")
    if balance_issues:
        errors.extend(balance_issues)
    else:
        print("OK: Balanced structural HTML tags")

    seen_ids: Set[str] = set()
    dup_ids: List[str] = []
    for el_id in parser.ids:
        if el_id in seen_ids:
            dup_ids.append(el_id)
        seen_ids.add(el_id)
    if dup_ids:
        errors.append(f"Duplicate HTML IDs: {sorted(set(dup_ids))}")
    else:
        print(f"OK: Unique HTML IDs ({len(seen_ids)})")

    broken_links = sorted({link for link in parser.hash_links if link and link not in seen_ids})
    if broken_links:
        errors.append(f"Broken internal #anchor links: {broken_links}")
    else:
        print(f"OK: Internal #anchor links resolved ({len(set(parser.hash_links))})")

    unreplaced_pg = sorted(set(re.findall(r"\{\{PG:[^}]+\}\}", content)))
    if unreplaced_pg:
        errors.append(f"Unreplaced TOC page placeholders: {unreplaced_pg}")
    elif TOC_PAGES_FILE.exists():
        toc_data = json.loads(TOC_PAGES_FILE.read_text(encoding="utf-8"))
        if not isinstance(toc_data, dict):
            errors.append(f"{TOC_PAGES_FILE} is not a JSON object")
        else:
            bad_vals = {
                k: v for k, v in toc_data.items() if not isinstance(v, int) or isinstance(v, bool) or v < 1
            }
            if bad_vals:
                errors.append(f"Invalid TOC page numbers in {TOC_PAGES_FILE}: {bad_vals}")
            elif parser.toc_placeholder_dashes:
                errors.append(f"Found {parser.toc_placeholder_dashes} missing TOC page number(s) ('—')")
            else:
                print(f"OK: TOC page numbers populated ({len(toc_data)} entries)")

    # 3. Extract and check every Python code card (strict 3.9+ AST + 3.10+ annotation/stdlib checks)
    py_cards = [(label, code) for classes, label, code in parser.code_cards if "py" in classes]
    print(f"Found {len(py_cards)} Python code blocks.")
    py_err_count = 0
    if not py_cards:
        errors.append("No Python code blocks found (check .code-card.py markup)")
        py_err_count = 1
    for idx, (label, code) in enumerate(py_cards, 1):
        issues = check_python_39_compat(code, label or f"py block #{idx}")
        if issues:
            errors.extend(issues)
            py_err_count += len(issues)
    if py_err_count == 0:
        print("OK: Python 3.9 AST & compatibility check passed.")

    # 4. Extract and execute every SQL code card on in-memory SQLite (+ FTS5)
    sql_cards = [(label, code) for classes, label, code in parser.code_cards if "sql" in classes]
    print(f"Found {len(sql_cards)} SQL schema blocks.")
    sql_err_count = 0
    if not sql_cards:
        errors.append("No SQL code blocks found (check .code-card.sql markup)")
        sql_err_count = 1
    else:
        with contextlib.closing(sqlite3.connect(":memory:")) as conn:
            try:
                conn.execute("CREATE VIRTUAL TABLE __fts5_probe USING fts5(x)")
                conn.execute("DROP TABLE __fts5_probe")
            except sqlite3.OperationalError as exc:
                errors.append(f"SQLite FTS5 extension unavailable: {exc}")
                sql_err_count += 1
            for idx, (label, sql) in enumerate(sql_cards, 1):
                try:
                    conn.executescript(sql)
                except sqlite3.Error as exc:
                    errors.append(f"SQL error in '{label or f'sql block #{idx}'}': {exc}")
                    sql_err_count += 1
    if sql_err_count == 0:
        print("OK: SQLite + FTS5 execution check passed.")

    # 5. Inline reader script syntax check (when Node is available)
    js_issues = check_inline_js_syntax(parser.scripts)
    if js_issues:
        errors.extend(js_issues)
    elif shutil.which("node"):
        print(f"OK: Inline <script> syntax check passed ({len(parser.scripts)} block(s)).")

    # 6. Functional smoke tests
    run_smoke_tests()
    print("OK: Core Python math/chunk/citation tests passed.")

    if errors:
        print("\nFAILURES:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        sys.exit(1)

    print("\nALL BOOK CHECKS PASSED!")


if __name__ == "__main__":
    main()
