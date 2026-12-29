#!/usr/bin/env python3
"""Assemble modular HTML chapters into one offline self-contained web book."""

import html
import json
import re
import sys
from pathlib import Path
from typing import Dict, List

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

_SECTION_TOKEN_RE = re.compile(
    r"<!--.*?-->|<pre\b[^>]*>.*?</pre>|<section\b[^>]*>",
    re.S | re.I,
)
_DATA_UNIT_ATTR_RE = re.compile(r"\bdata-unit\s*=", re.I)

READER_JS = r"""
    (function () {
      var UNITS = __UNITS_JSON__;
      var MODE_KEY = "applied_ai_book_mode";
      var UNIT_KEY = "applied_ai_book_unit";
      var body = document.body;
      var screenBar = document.getElementById("screenBar");
      var progressBar = document.getElementById("readingProgressBar");
      var sel = document.getElementById("chapterJump");
      var modeFullBtn = document.getElementById("modeFullBtn");
      var modeChapterBtn = document.getElementById("modeChapterBtn");
      var printBtn = document.getElementById("printBtn");
      var prevBtn = document.getElementById("prevChapterBtn");
      var nextBtn = document.getElementById("nextChapterBtn");
      var navLabel = document.getElementById("chapterNavLabel");
      var sections = Array.prototype.slice.call(document.querySelectorAll("section[data-unit]"));
      var activeUnit = UNITS.length ? UNITS[0].id : "";
      var currentMode = "full";
      var barOffset = 72;
      var suppressScrollSpyUntil = 0;
      var scrollTicking = false;

      function safeGet(key) {
        try {
          return window.localStorage.getItem(key);
        } catch (_err) {
          return null;
        }
      }

      function safeSet(key, value) {
        try {
          window.localStorage.setItem(key, value);
        } catch (_err) {}
      }

      function prefersReducedMotion() {
        try {
          return Boolean(
            window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
          );
        } catch (_err) {
          return false;
        }
      }

      function scrollBehavior(requested) {
        return prefersReducedMotion() ? "auto" : requested;
      }

      function decodeHash(rawHash) {
        var stripped = rawHash ? rawHash.replace(/^#/, "") : "";
        if (!stripped) return "";
        try {
          return decodeURIComponent(stripped);
        } catch (_err) {
          return stripped;
        }
      }

      function isValidUnit(unitId) {
        for (var i = 0; i < UNITS.length; i++) {
          if (UNITS[i].id === unitId) return true;
        }
        return false;
      }

      function findUnitIndex(unitId) {
        for (var i = 0; i < UNITS.length; i++) {
          if (UNITS[i].id === unitId) return i;
        }
        return 0;
      }

      function readSavedMode() {
        return safeGet(MODE_KEY) === "chapter" ? "chapter" : "full";
      }

      function pushHash(id) {
        var currentId = decodeHash(window.location.hash);
        if (currentId === id) return;
        var nextHash = id ? "#" + encodeURIComponent(id) : window.location.pathname + window.location.search;
        try {
          window.history.pushState(null, "", nextHash);
        } catch (_err) {
          try {
            window.history.replaceState(null, "", nextHash);
          } catch (_err2) {}
        }
      }

      function resolveUnitFromHash(hashId) {
        if (!hashId) return null;
        var el = document.getElementById(hashId);
        if (!el) return null;
        var sec = el.closest ? el.closest("section[data-unit]") : null;
        if (sec) return { unitId: sec.getAttribute("data-unit"), target: el };
        return null;
      }

      function updateBarOffset() {
        if (!screenBar) return;
        var pos = window.getComputedStyle ? window.getComputedStyle(screenBar).position : "sticky";
        if (pos !== "sticky" && pos !== "fixed") {
          barOffset = 14;
        } else {
          var rect = screenBar.getBoundingClientRect();
          var height = rect && rect.height ? rect.height : 58;
          barOffset = Math.ceil(height + 14);
        }
        document.documentElement.style.setProperty("--bar-offset", barOffset + "px");
      }

      function focusElement(el) {
        if (!el || !el.focus) return;
        var hadTabindex = el.hasAttribute("tabindex");
        if (!hadTabindex) {
          el.setAttribute("tabindex", "-1");
        }
        try {
          el.focus({ preventScroll: true });
        } catch (_err) {
          try {
            el.focus();
          } catch (_err2) {}
        }
      }

      function renderUnitState(opts) {
        if (!UNITS.length) return;
        var idx = findUnitIndex(activeUnit);
        activeUnit = UNITS[idx].id;
        sections.forEach(function (sec) {
          if (sec.getAttribute("data-unit") === activeUnit) {
            sec.classList.add("is-active");
          } else {
            sec.classList.remove("is-active");
          }
        });
        if (sel) sel.value = activeUnit;
        if (prevBtn) prevBtn.disabled = idx === 0;
        if (nextBtn) nextBtn.disabled = idx === UNITS.length - 1;
        if (navLabel) {
          navLabel.textContent = (idx + 1) + " / " + UNITS.length + " · " + UNITS[idx].label;
        }
        if (!(opts && opts.skipSaveUnit)) {
          safeSet(UNIT_KEY, activeUnit);
        }
        updateProgress();
      }

      function updateProgress() {
        if (!progressBar || !UNITS.length) return;
        var docEl = document.documentElement;
        var scrollTop = window.pageYOffset || docEl.scrollTop || 0;
        var maxScroll = Math.max(0, docEl.scrollHeight - window.innerHeight);
        var ratio = 0;
        if (currentMode === "chapter") {
          var idx = findUnitIndex(activeUnit);
          var within = maxScroll > 0 ? Math.min(1, Math.max(0, scrollTop / maxScroll)) : 1;
          ratio = (idx + within) / UNITS.length;
        } else {
          ratio = maxScroll > 0 ? scrollTop / maxScroll : 1;
        }
        ratio = Math.min(1, Math.max(0, ratio));
        progressBar.style.width = (ratio * 100).toFixed(2) + "%";
      }

      function updateActiveUnitFromScroll() {
        if (currentMode !== "full" || Date.now() < suppressScrollSpyUntil || !UNITS.length) {
          return;
        }
        var docEl = document.documentElement;
        var scrollTop = window.pageYOffset || docEl.scrollTop || 0;
        var maxScroll = Math.max(0, docEl.scrollHeight - window.innerHeight);
        var detected = UNITS[0].id;
        if (maxScroll > 0 && scrollTop >= maxScroll - 2) {
          detected = UNITS[UNITS.length - 1].id;
        } else {
          var threshold = barOffset + 48;
          for (var i = 0; i < UNITS.length; i++) {
            var anchor = document.getElementById(UNITS[i].id);
            if (!anchor) continue;
            if (anchor.getBoundingClientRect().top <= threshold) {
              detected = UNITS[i].id;
            } else {
              break;
            }
          }
        }
        if (detected !== activeUnit) {
          activeUnit = detected;
          renderUnitState();
        }
      }

      function onScroll() {
        if (scrollTicking) return;
        scrollTicking = true;
        var run = function () {
          scrollTicking = false;
          updateActiveUnitFromScroll();
          updateProgress();
        };
        if (window.requestAnimationFrame) {
          window.requestAnimationFrame(run);
        } else {
          window.setTimeout(run, 16);
        }
      }

      function scrollToTarget(target, behavior) {
        if (!target) return;
        updateBarOffset();
        target.scrollIntoView({ behavior: scrollBehavior(behavior), block: "start" });
      }

      function setMode(mode, opts) {
        opts = opts || {};
        var prevMode = currentMode;
        currentMode = mode === "chapter" ? "chapter" : "full";
        body.classList.toggle("mode-chapter", currentMode === "chapter");
        body.classList.toggle("mode-full", currentMode === "full");
        if (modeFullBtn) {
          modeFullBtn.classList.toggle("is-selected", currentMode === "full");
          modeFullBtn.setAttribute("aria-pressed", String(currentMode === "full"));
        }
        if (modeChapterBtn) {
          modeChapterBtn.classList.toggle("is-selected", currentMode === "chapter");
          modeChapterBtn.setAttribute("aria-pressed", String(currentMode === "chapter"));
        }
        if (!opts.skipSave) {
          safeSet(MODE_KEY, currentMode);
        }
        renderUnitState({ skipSaveUnit: Boolean(opts.skipSave) });
        if (!opts.skipScroll) {
          updateBarOffset();
          if (currentMode === "chapter") {
            window.scrollTo({ top: 0, behavior: "auto" });
          } else if (prevMode === "chapter") {
            var anchor = document.getElementById(activeUnit);
            if (anchor && activeUnit !== UNITS[0].id) {
              suppressScrollSpyUntil = Date.now() + 300;
              scrollToTarget(anchor, "auto");
            } else {
              window.scrollTo({ top: 0, behavior: "auto" });
            }
          }
          updateProgress();
        }
      }

      function goToUnit(unitId, scrollTarget, opts) {
        opts = opts || {};
        activeUnit = unitId;
        renderUnitState();
        var isChapterRoot = !scrollTarget || scrollTarget.id === unitId;
        var target = scrollTarget || document.getElementById(unitId);
        var behavior = opts.instant ? "auto" : "smooth";

        if (currentMode === "chapter" && isChapterRoot) {
          window.scrollTo({ top: 0, behavior: "auto" });
          updateProgress();
        } else if (target) {
          suppressScrollSpyUntil = Date.now() + (behavior === "smooth" ? 650 : 250);
          scrollToTarget(target, behavior);
          updateProgress();
        } else {
          window.scrollTo({ top: 0, behavior: scrollBehavior(behavior) });
          updateProgress();
        }

        if (opts.moveFocus && target) {
          focusElement(target);
        }
      }

      function handleHash(rawHash) {
        var id = decodeHash(rawHash);
        if (!id) {
          if (UNITS.length) {
            goToUnit(UNITS[0].id, null, { instant: true });
          }
          return;
        }
        var match = resolveUnitFromHash(id);
        if (!match) return;
        goToUnit(match.unitId, match.target, { instant: true });
      }

      function stepUnit(delta, triggerBtn) {
        var idx = findUnitIndex(activeUnit);
        var nextIdx = idx + delta;
        if (nextIdx < 0 || nextIdx >= UNITS.length) return;
        var id = UNITS[nextIdx].id;
        pushHash(id);
        var willDisable = nextIdx === 0 || nextIdx === UNITS.length - 1;
        goToUnit(id, null, { moveFocus: Boolean(triggerBtn && willDisable) });
      }

      function copyFallback(text) {
        var prevActive = document.activeElement;
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.top = "-9999px";
        ta.style.left = "-9999px";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        var ok = false;
        try {
          ta.select();
          ta.setSelectionRange(0, text.length);
          ok = document.execCommand("copy");
        } catch (_err) {
          ok = false;
        }
        document.body.removeChild(ta);
        if (prevActive && prevActive.focus) {
          try {
            prevActive.focus({ preventScroll: true });
          } catch (_err2) {}
        }
        return ok;
      }

      function copyText(text, done) {
        if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
          navigator.clipboard.writeText(text).then(
            function () { done(true); },
            function () { done(copyFallback(text)); }
          );
          return;
        }
        done(copyFallback(text));
      }

      function injectCopyButtons() {
        var cards = document.querySelectorAll(".code-card");
        Array.prototype.forEach.call(cards, function (card) {
          var head = card.querySelector(".code-head");
          var pre = card.querySelector("pre");
          if (!head || !pre || head.querySelector(".copy-btn")) return;

          var fileSpan = head.querySelector(".code-file");
          var labelText = fileSpan ? fileSpan.textContent.trim() : "";
          var rightWrap = head.querySelector(".code-head-right");
          if (!rightWrap) {
            rightWrap = document.createElement("span");
            rightWrap.className = "code-head-right";
            if (fileSpan) {
              fileSpan.parentNode.insertBefore(rightWrap, fileSpan);
              rightWrap.appendChild(fileSpan);
            } else {
              head.appendChild(rightWrap);
            }
          }

          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "copy-btn";
          btn.textContent = "Copy";
          btn.setAttribute("aria-label", labelText ? "Copy " + labelText : "Copy code snippet");
          var resetTimer = null;
          btn.addEventListener("click", function () {
            var code = pre.textContent || "";
            copyText(code, function (ok) {
              if (resetTimer) window.clearTimeout(resetTimer);
              btn.classList.remove("is-copied", "is-error");
              if (ok) {
                btn.classList.add("is-copied");
                btn.textContent = "Copied";
              } else {
                btn.classList.add("is-error");
                btn.textContent = "Failed";
              }
              resetTimer = window.setTimeout(function () {
                btn.classList.remove("is-copied", "is-error");
                btn.textContent = "Copy";
              }, 1800);
            });
          });
          rightWrap.appendChild(btn);
        });
      }

      function injectHintToggles() {
        var strips = document.querySelectorAll(".hint-strip");
        Array.prototype.forEach.call(strips, function (strip, idx) {
          var flipped = strip.querySelector(".hint-flipped");
          if (!flipped || strip.querySelector(".hint-toggle")) return;
          if (!flipped.id) {
            flipped.id = "hint-text-" + (idx + 1);
          }
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "hint-toggle";
          btn.textContent = "Reveal hint";
          btn.setAttribute("aria-expanded", "false");
          btn.setAttribute("aria-controls", flipped.id);
          btn.addEventListener("click", function () {
            var revealed = strip.classList.toggle("is-revealed");
            btn.setAttribute("aria-expanded", String(revealed));
            btn.textContent = revealed ? "Hide hint" : "Reveal hint";
          });
          strip.insertBefore(btn, flipped);
        });
      }

      function wrapTables() {
        var tables = document.querySelectorAll("table.book-table, table.log-table");
        Array.prototype.forEach.call(tables, function (tbl) {
          var parent = tbl.parentElement;
          if (!parent || parent.classList.contains("table-wrap")) return;
          var wrap = document.createElement("div");
          wrap.className = "table-wrap";
          parent.insertBefore(wrap, tbl);
          wrap.appendChild(tbl);
        });
      }

      if (modeFullBtn) {
        modeFullBtn.addEventListener("click", function () {
          if (currentMode !== "full") setMode("full");
        });
      }
      if (modeChapterBtn) {
        modeChapterBtn.addEventListener("click", function () {
          if (currentMode !== "chapter") setMode("chapter");
        });
      }
      if (printBtn) {
        printBtn.addEventListener("click", function () {
          window.print();
        });
      }
      if (sel) {
        sel.addEventListener("change", function () {
          if (!sel.value) return;
          pushHash(sel.value);
          goToUnit(sel.value, null, { moveFocus: true });
        });
      }
      if (prevBtn) {
        prevBtn.addEventListener("click", function () {
          stepUnit(-1, prevBtn);
        });
      }
      if (nextBtn) {
        nextBtn.addEventListener("click", function () {
          stepUnit(1, nextBtn);
        });
      }

      document.addEventListener("click", function (ev) {
        if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) {
          return;
        }
        var link = ev.target && ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
        if (!link) return;
        var id = decodeHash(link.getAttribute("href"));
        var match = resolveUnitFromHash(id);
        if (!match) return;
        ev.preventDefault();
        pushHash(id);
        goToUnit(match.unitId, match.target, { moveFocus: true });
      });

      document.addEventListener("keydown", function (ev) {
        if (currentMode !== "chapter" || ev.defaultPrevented) return;
        if (ev.metaKey || ev.ctrlKey || ev.altKey || ev.shiftKey) return;
        if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
        var target = ev.target;
        var tag = target && target.tagName ? target.tagName.toUpperCase() : "";
        if (
          tag === "INPUT" ||
          tag === "TEXTAREA" ||
          tag === "SELECT" ||
          tag === "BUTTON" ||
          tag === "A" ||
          (target && target.isContentEditable) ||
          (target && target.closest && target.closest("pre, code, .screen-bar, .chapter-nav"))
        ) {
          return;
        }
        var selection = window.getSelection ? window.getSelection() : null;
        if (selection && String(selection).length > 0) return;
        stepUnit(ev.key === "ArrowLeft" ? -1 : 1, null);
      });

      window.addEventListener("hashchange", function () {
        handleHash(window.location.hash);
      });
      window.addEventListener("scroll", onScroll, { passive: true });
      window.addEventListener("resize", function () {
        updateBarOffset();
        updateProgress();
      }, { passive: true });
      window.addEventListener("load", function () {
        updateBarOffset();
        updateProgress();
      });

      if (window.ResizeObserver && screenBar) {
        try {
          new window.ResizeObserver(function () {
            updateBarOffset();
          }).observe(screenBar);
        } catch (_err) {}
      }

      var savedMode = readSavedMode();
      var initialMatch = resolveUnitFromHash(decodeHash(window.location.hash));
      if (initialMatch) {
        activeUnit = initialMatch.unitId;
      } else if (savedMode === "chapter") {
        var savedUnit = safeGet(UNIT_KEY);
        if (savedUnit && isValidUnit(savedUnit)) {
          activeUnit = savedUnit;
        }
      }

      updateBarOffset();
      setMode(savedMode, { skipSave: true, skipScroll: true });
      injectCopyButtons();
      injectHintToggles();
      wrapTables();

      if (initialMatch) {
        suppressScrollSpyUntil = Date.now() + 300;
        scrollToTarget(initialMatch.target, "auto");
      }
      updateProgress();
    })();
"""


def load_toc_pages() -> Dict[str, object]:
    if not TOC_PAGES_FILE.exists():
        return {}
    data = json.loads(TOC_PAGES_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {TOC_PAGES_FILE}, got {type(data).__name__}")
    return data


def inject_toc_pages(markup: str, toc_pages: Dict[str, object]) -> str:
    missing: List[str] = []

    def repl(match: re.Match) -> str:
        key = match.group(1)
        val = toc_pages.get(key)
        if val is not None and not isinstance(val, bool):
            return html.escape(str(val))
        if key not in missing:
            missing.append(key)
        return "—"

    rendered = re.sub(r"\{\{PG:([a-zA-Z0-9_\-]+)\}\}", repl, markup)
    if missing:
        print(f"WARNING: Missing TOC page numbers for keys: {missing}", file=sys.stderr)
    return rendered


def tag_chapter_sections(markup: str, unit_id: str) -> str:
    """Tag each HTML <section> (ignoring comments and <pre>) with data-unit."""
    safe_id = html.escape(unit_id, quote=True)

    def repl(match: re.Match) -> str:
        token = match.group(0)
        if token.startswith("<!--") or token[:4].lower() == "<pre":
            return token
        if _DATA_UNIT_ATTR_RE.search(token):
            return token
        return re.sub(r"^<section\b", f'<section data-unit="{safe_id}"', token, count=1, flags=re.I)

    return _SECTION_TOKEN_RE.sub(repl, markup)


def build() -> None:
    css_path = SRC_DIR / "styles.css"
    if not css_path.exists():
        raise FileNotFoundError(f"Missing stylesheet: {css_path}")
    css = css_path.read_text(encoding="utf-8")

    parts: List[str] = []
    nav_options: List[str] = []
    units: List[Dict[str, str]] = []

    for filename, label in CHAPTER_ORDER:
        path = CHAPTERS_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing chapter file: {path}")
        anchor = Path(filename).stem
        content = path.read_text(encoding="utf-8")
        parts.append(tag_chapter_sections(content, anchor))
        nav_options.append(
            f'<option value="{html.escape(anchor, quote=True)}">{html.escape(label)}</option>'
        )
        units.append({"id": anchor, "label": label})

    body_html = "\n\n".join(parts)
    body_html = inject_toc_pages(body_html, load_toc_pages())
    units_json = (
        json.dumps(units)
        .replace("</", "<\\/")
        .replace("<!--", "<\\!--")
    )
    reader_js = READER_JS.replace("__UNITS_JSON__", units_json)

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="description" content="Self-paced Applied AI Engineer field workbook covering TypeScript, Python (3.9+), raw HTTP LLM APIs, hybrid RAG in SQLite, agents, MCP servers, and automated evals." />
  <meta name="color-scheme" content="light" />
  <meta name="theme-color" content="#fffdf9" />
  <title>Applied AI Engineer — Field Workbook</title>
  <style>
{css}
  </style>
</head>
<body class="mode-full">
  <a class="skip-link" href="#mainContent">Skip to content</a>
  <header class="screen-bar" id="screenBar">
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
        <option value="" disabled>Jump to chapter...</option>
        {''.join(nav_options)}
      </select>
      <a class="btn-link" href="./applied-ai-engineer-workbook.pdf" download>Download PDF</a>
      <button type="button" class="btn-print" id="printBtn">Print / Save as PDF</button>
    </div>
    <div class="reading-progress" aria-hidden="true">
      <div class="reading-progress-bar" id="readingProgressBar"></div>
    </div>
  </header>

  <main class="book" id="mainContent" tabindex="-1">
{body_html}
  </main>

  <nav class="chapter-nav" id="chapterNav" aria-label="Chapter navigation">
    <button type="button" class="chapter-nav-btn" id="prevChapterBtn">&larr; Previous</button>
    <span class="chapter-nav-label" id="chapterNavLabel" aria-live="polite" aria-atomic="true"></span>
    <button type="button" class="chapter-nav-btn" id="nextChapterBtn">Next &rarr;</button>
  </nav>

  <script>
{reader_js}
  </script>
</body>
</html>
"""
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(full_html, encoding="utf-8")
    print(f"Built {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
