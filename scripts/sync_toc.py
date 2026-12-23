#!/usr/bin/env python3
"""Two-pass build + headless Chromium PDF export + exact TOC page sync (Linux & macOS)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
BUILD_PY = ROOT / "scripts" / "build.py"
INSPECT_PY = ROOT / "scripts" / "inspect_pdf.py"
HTML = ROOT / "docs" / "index.html"
PDF = ROOT / "docs" / "applied-ai-engineer-workbook.pdf"
TOC_JSON = ROOT / "src" / "toc_pages.json"
RENDERS = ROOT / "renders"

MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def check_pypdf() -> None:
    try:
        import pypdf  # noqa: F401
    except ImportError:
        print("Missing dependency: pypdf. Run: pip3 install -r requirements.txt", file=sys.stderr)
        sys.exit(2)


def find_chrome() -> str:
    env_bin = os.environ.get("CHROME_BIN")
    if env_bin and Path(env_bin).exists():
        return env_bin
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    if Path(MAC_CHROME).exists():
        return MAC_CHROME
    raise FileNotFoundError(
        "Google Chrome or Chromium not found. Install Chromium or set CHROME_BIN=/path/to/chrome."
    )


def export_pdf(chrome_bin: str) -> None:
    user_data_dir = tempfile.mkdtemp(prefix="chrome-pdf-")
    try:
        cmd = [
            chrome_bin,
            "--headless=new",
            "--disable-gpu",
            f"--user-data-dir={user_data_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={PDF}",
            HTML.resolve().as_uri(),
        ]
        if sys.platform.startswith("linux") or os.environ.get("CHROME_NO_SANDBOX") == "1":
            cmd.insert(3, "--no-sandbox")
        subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL)
    finally:
        shutil.rmtree(user_data_dir, ignore_errors=True)


def parse_toc_json(stdout: str) -> dict:
    start = stdout.index("JSON_START") + len("JSON_START")
    end = stdout.index("JSON_END")
    return json.loads(stdout[start:end].strip())


def main() -> None:
    check_pypdf()
    chrome_bin = find_chrome()
    print(f"Using browser: {chrome_bin}")

    # Pass 1: build HTML + export PDF + extract real page numbers
    subprocess.run([sys.executable, str(BUILD_PY)], check=True)
    export_pdf(chrome_bin)
    res = subprocess.run([sys.executable, str(INSPECT_PY), str(PDF)], check=True, capture_output=True, text=True)
    print(res.stdout)

    toc_data = parse_toc_json(res.stdout)
    TOC_JSON.write_text(json.dumps(toc_data, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(toc_data)} verified TOC entries to {TOC_JSON}")

    # Pass 2: rebuild HTML with synced TOC numbers + re-export final PDF
    subprocess.run([sys.executable, str(BUILD_PY)], check=True)
    export_pdf(chrome_bin)

    check_pages = [
        "1",
        "2",
        "3",
        "4",
        "5",
        str(toc_data.get("ch03", 25)),
        str(toc_data.get("app_a", 57) + 1),
        str(toc_data.get("app_b", 60)),
    ]
    res2 = subprocess.run(
        [sys.executable, str(INSPECT_PY), str(PDF), str(RENDERS)] + check_pages,
        check=True,
        capture_output=True,
        text=True,
    )
    toc_data2 = parse_toc_json(res2.stdout)
    assert toc_data == toc_data2, f"TOC shifted after injection!\n{toc_data}\nvs\n{toc_data2}"

    print("CONFIRMED: Final PDF page numbers match Table of Contents 100%!")
    print(f"Final PDF size: {PDF.stat().st_size:,} bytes")
    for line in res2.stdout.splitlines():
        if line.startswith("TOTAL_PAGES=") or line.startswith("PAGE ") or line.startswith("INFO:"):
            print(line)


if __name__ == "__main__":
    main()
