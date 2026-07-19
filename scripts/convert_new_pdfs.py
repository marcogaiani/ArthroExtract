from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from docling.document_converter import DocumentConverter

# Surfaces docling's own internal progress logs (page processing, model
# loading, etc.) instead of running silently.
logging.basicConfig(level=logging.INFO, format="%(message)s")

# Anchored to the project root (one level up from scripts/), so this
# works no matter what directory you run the command from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "data" / "input"
OUTPUT_DIR = PROJECT_ROOT / "data" / "md"

HEARTBEAT_SECONDS = 15


def _heartbeat(filename: str, start_time: float, stop_event: threading.Event) -> None:
    while not stop_event.wait(HEARTBEAT_SECONDS):
        elapsed = int(time.time() - start_time)
        print(f"  ... still converting {filename} ({elapsed}s elapsed)")


def _convert_with_heartbeat(converter: DocumentConverter, pdf: Path):
    stop_event = threading.Event()
    start_time = time.time()
    thread = threading.Thread(
        target=_heartbeat, args=(pdf.name, start_time, stop_event), daemon=True
    )
    thread.start()
    try:
        result = converter.convert(str(pdf))
    finally:
        stop_event.set()
        thread.join()
    elapsed = time.time() - start_time
    print(f"  done in {elapsed:.1f}s")
    return result


def main() -> None:
    if not INPUT_DIR.exists():
        print(f"Input directory not found: {INPUT_DIR}")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    pdfs = sorted(INPUT_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {INPUT_DIR}")
        return

    new_pdfs = [
        pdf for pdf in pdfs
        if not (OUTPUT_DIR / f"{pdf.stem}_docling.md").exists()
    ]

    if not new_pdfs:
        print(f"Nothing new -- all {len(pdfs)} PDF(s) in {INPUT_DIR} already converted.")
        return

    converter = DocumentConverter()
    for i, pdf in enumerate(new_pdfs, start=1):
        output_path = OUTPUT_DIR / f"{pdf.stem}_docling.md"
        print(f"[{i}/{len(new_pdfs)}] Converting {pdf.name} -> {output_path.name}")
        result = _convert_with_heartbeat(converter, pdf)
        output_path.write_text(result.document.export_to_markdown(), encoding="utf-8")

    print(f"Done. Converted {len(new_pdfs)} new file(s).")


if __name__ == "__main__":
    main()
