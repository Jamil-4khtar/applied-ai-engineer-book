#!/usr/bin/env python3
"""Two-pass build + headless Chromium PDF export + exact TOC page sync (Linux & macOS)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
BUILD_PY = ROOT / "scripts" / "build.py"
INSPECT_PY = ROOT / "scripts" / "inspect_pdf.py"
HTML = ROOT / "docs" / "index.html"
PDF = ROOT / "docs" / "applied-ai-engineer-workbook.pdf"
TOC_JSON = ROOT / "src" / "toc_pages.json"
RENDERS = ROOT / "renders"

MAC_CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)


def check_pypdf() -> None:
    try:
        import pypdf  # noqa: F401
    except ImportError:
        print("Missing dependency: pypdf. Run: pip3 install -r requirements.txt", file=sys.stderr)
        sys.exit(2)


def find_chrome() -> str:
    env_bin = os.environ.get("CHROME_BIN")
    if env_bin:
        if Path(env_bin).is_file():
            return env_bin
        resolved = shutil.which(env_bin)
        if resolved:
            return resolved
        print(f"WARNING: CHROME_BIN={env_bin!r} not found; searching PATH.", file=sys.stderr)
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    for mac_path in MAC_CHROME_PATHS:
        if Path(mac_path).is_file():
            return mac_path
    raise FileNotFoundError(
        "Google Chrome or Chromium not found. Install Chromium or set CHROME_BIN=/path/to/chrome."
    )


def export_pdf(chrome_bin: str) -> None:
    user_data_dir = tempfile.mkdtemp(prefix="chrome-pdf-")
    tmp_pdf = PDF.with_suffix(".tmp.pdf")
    try:
        PDF.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            chrome_bin,
            "--headless=new",
            "--disable-gpu",
        ]
        if sys.platform.startswith("linux") or os.environ.get("CHROME_NO_SANDBOX") == "1":
            cmd.extend(["--no-sandbox", "--disable-dev-shm-usage"])
        cmd.extend(
            [
                f"--user-data-dir={user_data_dir}",
                "--no-pdf-header-footer",
                f"--print-to-pdf={tmp_pdf}",
                HTML.resolve().as_uri(),
            ]
        )
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            if res.stdout:
                print(res.stdout, file=sys.stderr)
            if res.stderr:
                print(res.stderr, file=sys.stderr)
            raise RuntimeError(f"Chromium PDF export failed (exit {res.returncode}).")
        if not tmp_pdf.exists() or tmp_pdf.stat().st_size == 0:
            if res.stderr:
                print(res.stderr, file=sys.stderr)
            raise RuntimeError(f"Chromium exited 0 but did not write a non-empty PDF to {tmp_pdf}.")
        os.replace(tmp_pdf, PDF)
    finally:
        tmp_pdf.unlink(missing_ok=True)
        shutil.rmtree(user_data_dir, ignore_errors=True)


def parse_toc_json(stdout: str) -> Dict[str, int]:
    try:
        start = stdout.index("JSON_START") + len("JSON_START")
        end = stdout.index("JSON_END", start)
    except ValueError as exc:
        raise RuntimeError(f"inspect_pdf.py output missing JSON_START/JSON_END markers:\n{stdout}") from exc
    data = json.loads(stdout[start:end].strip())
    if not isinstance(data, dict) or not data:
        raise RuntimeError(f"inspect_pdf.py returned empty or invalid TOC JSON: {data!r}")
    return data


def main() -> None:
    check_pypdf()
    chrome_bin = find_chrome()
    print(f"Using browser: {chrome_bin}")

    prev_toc_text: Optional[str] = TOC_JSON.read_text(encoding="utf-8") if TOC_JSON.exists() else None
    tmp_toc = TOC_JSON.with_suffix(".tmp.json")

    # Pass 1: build HTML + export PDF + extract real page numbers
    subprocess.run([sys.executable, str(BUILD_PY)], check=True)
    export_pdf(chrome_bin)
    res = subprocess.run(
        [sys.executable, str(INSPECT_PY), "--strict", str(PDF)],
        check=True,
        capture_output=True,
        text=True,
    )
    print(res.stdout)
    if res.stderr:
        print(res.stderr, file=sys.stderr)

    toc_data = parse_toc_json(res.stdout)

    try:
        tmp_toc.write_text(json.dumps(toc_data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_toc, TOC_JSON)
        print(f"Saved {len(toc_data)} verified TOC entries to {TOC_JSON}")

        # Pass 2: rebuild HTML with synced TOC numbers + re-export final PDF
        subprocess.run([sys.executable, str(BUILD_PY)], check=True)
        export_pdf(chrome_bin)

        raw_pages: List[str] = ["1", "2", "3", "4", "5"]
        for key, offset in (("ch03", 0), ("app_a", 1), ("app_b", 0)):
            if key in toc_data:
                raw_pages.append(str(toc_data[key] + offset))
        check_pages = list(dict.fromkeys(raw_pages))

        res2 = subprocess.run(
            [sys.executable, str(INSPECT_PY), "--strict", str(PDF), str(RENDERS)] + check_pages,
            check=True,
            capture_output=True,
            text=True,
        )
        if res2.stderr:
            print(res2.stderr, file=sys.stderr)
        toc_data2 = parse_toc_json(res2.stdout)
        if toc_data != toc_data2:
            diffs = {
                k: (toc_data.get(k), toc_data2.get(k))
                for k in sorted(set(toc_data) | set(toc_data2))
                if toc_data.get(k) != toc_data2.get(k)
            }
            raise RuntimeError(f"TOC shifted after injection: {diffs}")
    except Exception:
        if prev_toc_text is not None:
            TOC_JSON.write_text(prev_toc_text, encoding="utf-8")
        else:
            TOC_JSON.unlink(missing_ok=True)
        raise
    finally:
        tmp_toc.unlink(missing_ok=True)

    print("CONFIRMED: Final PDF page numbers match Table of Contents 100%!")
    print(f"Final PDF size: {PDF.stat().st_size:,} bytes")
    for line in res2.stdout.splitlines():
        if line.startswith("TOTAL_PAGES=") or line.startswith("PAGE ") or line.startswith("INFO:"):
            print(line)


if __name__ == "__main__":
    main()
