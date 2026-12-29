# Applied AI Engineer — Field Workbook

A self-paced workbook for full-stack and MERN developers learning applied AI engineering through one running project: a **Docs & Notes Q&A Copilot** (`v0` to `v5`).

Every code example is shown in both **TypeScript** and **Python (3.9+)** using raw HTTP and local **SQLite**, with inline vector SVG diagrams, upside-down hints (with a reveal toggle on screen), and a full Answer Key.

## Ways to read

- **Online (GitHub Pages):** Open the published site to read either **Chapter by chapter** (`←` / `→` keys navigate chapters) or as one **Full book**. Use the toggle in the top bar.
- **Offline HTML:** Save `docs/index.html` and open it in any browser. It needs no internet connection. (Keep `applied-ai-engineer-workbook.pdf` in the same folder if you want the **Download PDF** button to work offline.)
- **PDF copy:** Download `docs/applied-ai-engineer-workbook.pdf` (A4 print edition) directly from the top bar, or click **Print / Save as PDF** in the browser. Printing always includes every chapter.

## Folder layout

```text
applied-ai-engineer-book/
├── src/
│   ├── styles.css                         # Editorial styles, reader toggle, A4 print CSS
│   ├── toc_pages.json                     # Synced page numbers for Table of Contents
│   └── chapters/                          # 10 modular HTML chapter files
├── scripts/
│   ├── build.py                           # Compiles src/ into docs/index.html
│   ├── verify_snippets.py                 # Checks offline assets, HTML/links, Python 3.9+ AST, SQLite/FTS5, TOC
│   ├── inspect_pdf.py                     # Reads PDF page numbers via pypdf (Linux/macOS)
│   └── sync_toc.py                        # Two-pass HTML -> Chromium PDF -> TOC sync
├── docs/                                  # Published straight to GitHub Pages
│   ├── .nojekyll                          # Serves static files without Jekyll
│   ├── index.html                         # Compiled single-file web book
│   └── applied-ai-engineer-workbook.pdf   # Pre-built A4 PDF
├── requirements.txt                       # pypdf for cross-platform PDF page sync
└── .gitignore
```

## Rebuild & verify

Build the HTML book and run automated checks (Python 3 standard library only; Node.js is used automatically for inline JS syntax checking if installed):

```bash
python3 scripts/build.py
python3 scripts/verify_snippets.py
```

Regenerate the PDF and sync Table of Contents page numbers (works on Linux and macOS with Google Chrome or Chromium installed):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 scripts/sync_toc.py
```

Set `CHROME_BIN=/path/to/chrome` if Google Chrome or Chromium is not on your `PATH`. Preview PNGs are saved inside `renders/` when `pdftoppm` is installed (`poppler-utils` on Linux or `brew install poppler` on macOS) and are ignored by Git.

## Publish with GitHub Pages

1. Push this repository to a **public** GitHub repository named `applied-ai-engineer-book`.
2. Open the repository on GitHub and go to **Settings → Pages**.
3. Under **Build and deployment**, choose **Deploy from a branch**.
4. Select branch **`main`** and folder **`/docs`**, then click **Save**.
5. After about a minute, your book is live at `https://<your-username>.github.io/applied-ai-engineer-book/`.

## Copyright / License

No open-source `LICENSE` file is included yet. All rights are reserved while this workbook is in active editing.
