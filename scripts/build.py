#!/usr/bin/env python3
"""Assemble modular HTML chapters into one offline self-contained web book."""

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
CHAPTERS_DIR = SRC_DIR / "chapters"
TOC_PAGES_FILE = SRC_DIR / "toc_pages.json"
OUT_HTML = ROOT / "docs" / "index.html"

CHAPTER_ORDER = [
    ("front_matter.html", "Cover & Front Matter"),
    ("ch00_rules.html", "Ch 0 · The 5 Operating Rules"),
    ("ch01_phase0.html", "Ch 1 · Phase 0: Language Bridge"),
    ("ch02_phase1.html", "Ch 2 · Phase 1: LLM Foundations"),
    ("ch03_phase2.html", "Ch 3 · Phase 2: Production RAG"),
    ("ch04_phase3.html", "Ch 4 · Phase 3: Agents & MCP"),
    ("ch05_phase4.html", "Ch 5 · Phase 4: Production Evals"),
    ("ch06_phase5.html", "Ch 6 · Phase 5: Capstone Project"),
    ("appendix_a.html", "Appendix A · Cheat Sheets & Prompts"),
    ("appendix_b_answers.html", "Appendix B · Answer Key"),
]


def load_toc_pages() -> dict:
    if TOC_PAGES_FILE.exists():
        return json.loads(TOC_PAGES_FILE.read_text(encoding="utf-8"))
    return {}


def inject_toc_pages(markup: str, toc_pages: dict) -> str:
    def repl(match: re.Match) -> str:
        key = match.group(1)
        val = toc_pages.get(key)
        return str(val) if val is not None else "—"

    return re.sub(r"\{\{PG:([a-zA-Z0-9_\-]+)\}\}", repl, markup)


def tag_chapter_sections(markup: str, unit_id: str) -> str:
    """Tag each <section> in a chapter file so Chapter mode groups front matter pages."""
    return re.sub(r"<section\b", f'<section data-unit="{unit_id}"', markup)


def build() -> None:
    css = (SRC_DIR / "styles.css").read_text(encoding="utf-8")
    parts = []
    nav_options = []
    units = []

    for filename, label in CHAPTER_ORDER:
        path = CHAPTERS_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing chapter file: {path}")
        anchor = filename.replace(".html", "")
        content = path.read_text(encoding="utf-8")
        parts.append(tag_chapter_sections(content, anchor))
        nav_options.append(f'<option value="{anchor}">{html.escape(label)}</option>')
        units.append({"id": anchor, "label": label})

    body_html = "\n\n".join(parts)
    body_html = inject_toc_pages(body_html, load_toc_pages())
    units_json = json.dumps(units).replace("</", "<\\/")

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Applied AI Engineer — Field Workbook</title>
  <style>
{css}
  </style>
</head>
<body class="mode-full">
  <header class="screen-bar">
    <div>
      <span class="screen-bar-title">Applied AI Engineer — Field Workbook</span>
      <span class="screen-bar-sub">Offline HTML &amp; A4 print edition</span>
    </div>
    <div class="screen-bar-controls">
      <div class="mode-toggle" role="group" aria-label="Reading mode">
        <button type="button" class="mode-btn is-selected" id="modeFullBtn" aria-pressed="true">Full book</button>
        <button type="button" class="mode-btn" id="modeChapterBtn" aria-pressed="false">Chapter</button>
      </div>
      <select id="chapterJump" aria-label="Jump to chapter">
        <option value="">Jump to chapter...</option>
        {''.join(nav_options)}
      </select>
      <a class="btn-link" href="./applied-ai-engineer-workbook.pdf" download>Download PDF</a>
      <button type="button" class="btn-print" onclick="window.print()">Print / Save as PDF</button>
    </div>
  </header>

  <main class="book">
{body_html}
  </main>

  <nav class="chapter-nav" id="chapterNav" aria-label="Chapter navigation">
    <button type="button" class="chapter-nav-btn" id="prevChapterBtn">&larr; Previous</button>
    <span class="chapter-nav-label" id="chapterNavLabel"></span>
    <button type="button" class="chapter-nav-btn" id="nextChapterBtn">Next &rarr;</button>
  </nav>

  <script>
    (function () {{
      var UNITS = {units_json};
      var STORAGE_KEY = "applied_ai_book_mode";
      var body = document.body;
      var sel = document.getElementById("chapterJump");
      var modeFullBtn = document.getElementById("modeFullBtn");
      var modeChapterBtn = document.getElementById("modeChapterBtn");
      var prevBtn = document.getElementById("prevChapterBtn");
      var nextBtn = document.getElementById("nextChapterBtn");
      var navLabel = document.getElementById("chapterNavLabel");
      var sections = Array.prototype.slice.call(document.querySelectorAll("section[data-unit]"));
      var activeUnit = UNITS[0].id;
      var currentMode = "full";

      function readSavedMode() {{
        try {{
          var v = window.localStorage.getItem(STORAGE_KEY);
          return v === "chapter" ? "chapter" : "full";
        }} catch (_err) {{
          return "full";
        }}
      }}

      function saveMode(mode) {{
        try {{
          window.localStorage.setItem(STORAGE_KEY, mode);
        }} catch (_err) {{}}
      }}

      function setHash(id) {{
        try {{
          window.history.replaceState(null, "", "#" + id);
        }} catch (_err) {{}}
      }}

      function findUnitIndex(unitId) {{
        for (var i = 0; i < UNITS.length; i++) {{
          if (UNITS[i].id === unitId) return i;
        }}
        return 0;
      }}

      function resolveUnitFromHash(hashId) {{
        if (!hashId) return null;
        var el = document.getElementById(hashId);
        if (!el) return null;
        var sec = el.closest ? el.closest("section[data-unit]") : null;
        if (sec) return {{ unitId: sec.getAttribute("data-unit"), target: el }};
        return null;
      }}

      function renderUnitState() {{
        var idx = findUnitIndex(activeUnit);
        activeUnit = UNITS[idx].id;
        sections.forEach(function (sec) {{
          if (sec.getAttribute("data-unit") === activeUnit) {{
            sec.classList.add("is-active");
          }} else {{
            sec.classList.remove("is-active");
          }}
        }});
        if (sel) sel.value = activeUnit;
        if (prevBtn) prevBtn.disabled = idx === 0;
        if (nextBtn) nextBtn.disabled = idx === UNITS.length - 1;
        if (navLabel) navLabel.textContent = (idx + 1) + " / " + UNITS.length + " · " + UNITS[idx].label;
      }}

      function setMode(mode) {{
        currentMode = mode === "chapter" ? "chapter" : "full";
        body.classList.toggle("mode-chapter", currentMode === "chapter");
        body.classList.toggle("mode-full", currentMode === "full");
        if (modeFullBtn) {{
          modeFullBtn.classList.toggle("is-selected", currentMode === "full");
          modeFullBtn.setAttribute("aria-pressed", String(currentMode === "full"));
        }}
        if (modeChapterBtn) {{
          modeChapterBtn.classList.toggle("is-selected", currentMode === "chapter");
          modeChapterBtn.setAttribute("aria-pressed", String(currentMode === "chapter"));
        }}
        saveMode(currentMode);
        renderUnitState();
      }}

      function goToUnit(unitId, scrollTarget) {{
        activeUnit = unitId;
        renderUnitState();
        var target = scrollTarget || document.getElementById(unitId);
        if (target) {{
          target.scrollIntoView({{ behavior: "smooth", block: "start" }});
        }} else {{
          window.scrollTo({{ top: 0, behavior: "smooth" }});
        }}
      }}

      function handleHash(rawHash) {{
        var id = rawHash ? rawHash.replace(/^#/, "") : "";
        var match = resolveUnitFromHash(id);
        if (!match) return;
        goToUnit(match.unitId, match.target);
      }}

      if (modeFullBtn) {{
        modeFullBtn.addEventListener("click", function () {{
          setMode("full");
        }});
      }}
      if (modeChapterBtn) {{
        modeChapterBtn.addEventListener("click", function () {{
          setMode("chapter");
          window.scrollTo({{ top: 0, behavior: "auto" }});
        }});
      }}
      if (sel) {{
        sel.addEventListener("change", function () {{
          if (!sel.value) return;
          setHash(sel.value);
          goToUnit(sel.value, document.getElementById(sel.value));
        }});
      }}
      if (prevBtn) {{
        prevBtn.addEventListener("click", function () {{
          var idx = findUnitIndex(activeUnit);
          if (idx > 0) {{
            var id = UNITS[idx - 1].id;
            setHash(id);
            goToUnit(id, null);
            window.scrollTo({{ top: 0, behavior: "smooth" }});
          }}
        }});
      }}
      if (nextBtn) {{
        nextBtn.addEventListener("click", function () {{
          var idx = findUnitIndex(activeUnit);
          if (idx < UNITS.length - 1) {{
            var id = UNITS[idx + 1].id;
            setHash(id);
            goToUnit(id, null);
            window.scrollTo({{ top: 0, behavior: "smooth" }});
          }}
        }});
      }}

      document.addEventListener("click", function (ev) {{
        var link = ev.target && ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
        if (!link) return;
        var hash = link.getAttribute("href");
        var id = hash ? hash.slice(1) : "";
        var match = resolveUnitFromHash(id);
        if (!match) return;
        if (currentMode === "chapter") {{
          ev.preventDefault();
          setHash(id);
          goToUnit(match.unitId, match.target);
        }}
      }});

      window.addEventListener("hashchange", function () {{
        handleHash(window.location.hash);
      }});

      var initialMatch = resolveUnitFromHash(window.location.hash.replace(/^#/, ""));
      if (initialMatch) {{
        activeUnit = initialMatch.unitId;
      }}
      setMode(readSavedMode());
      if (initialMatch) {{
        initialMatch.target.scrollIntoView({{ behavior: "auto", block: "start" }});
      }}
    }})();
  </script>
</body>
</html>
"""
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(full_html, encoding="utf-8")
    print(f"Built {OUT_HTML} ({len(full_html):,} bytes)")


if __name__ == "__main__":
    build()
