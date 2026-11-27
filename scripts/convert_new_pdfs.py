from __future__ import annotations

import argparse
import logging
import threading
import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import OcrMacOptions, PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

# Surfaces docling's own internal progress logs (page processing, model
# loading, etc.) instead of running silently.
logging.basicConfig(level=logging.INFO, format="%(message)s")

# Anchored to the project root (one level up from scripts/), so this
# works no matter what directory you run the command from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "data" / "input"
OUTPUT_DIR = PROJECT_ROOT / "data" / "md"

HEARTBEAT_SECONDS = 15


def _export_markdown(document) -> str:
    """
    docling's markdown exporter replaces every FormulaItem with the
    literal string "<!-- formula-not-decoded -->" whenever formula
    enrichment didn't run (do_formula_enrichment=False, the default) --
    discarding item.orig, which still holds the real extracted text. In
    scientific PDFs, most "formula" misclassifications are actually
    italic species-name headings, not real math (e.g. "Ateuchus bordoni
    Martínez & Martínez, 1990 Fig. 9A") -- losing that text silently
    drops the species from the whole downstream pipeline. Real bug: 28
    such placeholders in one document alone, 14 of them lost species
    with no other extractable heading.

    Substitute item.orig back in, in document order. Safe because every
    placeholder in the output corresponds 1:1, in the same order, to a
    FormulaItem with a truthy .orig (docling's exporter only emits the
    placeholder in exactly that case; see docling_core's markdown
    serializer). Falls back to the unmodified markdown if that
    assumption doesn't hold for a given document, rather than risk
    misplacing text.
    """
    markdown = document.export_to_markdown()
    formula_texts = [
        item.orig
        for item, _level in document.iterate_items()
        if type(item).__name__ == "FormulaItem" and item.orig
    ]
    parts = markdown.split("<!-- formula-not-decoded -->")
    if len(parts) - 1 != len(formula_texts):
        return markdown
    rebuilt = parts[0]
    for text, part in zip(formula_texts, parts[1:]):
        rebuilt += text + part
    return rebuilt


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


def _build_converter(*, force_ocr: bool, vision: bool = False) -> DocumentConverter:
    if not (force_ocr or vision):
        return DocumentConverter()

    # Some scanned "Separata"/offprint PDFs (old reprints digitized decades
    # ago) already carry an embedded text layer that is itself corrupted --
    # e.g. "Lactina" -> "L«ctina", "flava" -> "£lava". Docling only OCRs
    # pages it judges to be image-only; when a (bad) text layer already
    # exists, it trusts that layer and never runs OCR at all, so swapping
    # OCR engines changes nothing (confirmed: byte-identical output from
    # rapidocr vs ocrmac on the same corrupted-text-layer PDF). Real bug:
    # 1978_Separata_194_0.pdf's embedded text layer produced headings like
    # "L«ctina chalcoptera HAROLD" that no taxon-name regex could ever
    # match, silently dropping ~95% of that document's claims. Forcing a
    # full-page OCR pass discards the bad embedded layer and re-derives
    # text straight from the page image instead -- on the same file this
    # produced clean output ("Lactina chalcoptera HAROLD"). Not the
    # default: a good, born-digital text layer is strictly more accurate
    # than any OCR pass, so this should only be opted into for documents
    # already known/suspected to have a corrupted embedded layer.
    options = PdfPipelineOptions()
    options.do_ocr = True
    if vision:
        # Apple Vision (macOS only). Verified on the Libro Azul scans, whose
        # old Acrobat "Paper Capture" text layer garbled species names
        # ("Diabrctica baheala" for "Diabrotica balteata").
        options.ocr_options = OcrMacOptions(lang=["es-ES", "en-US"])
    options.ocr_options.force_full_page_ocr = True
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert PDFs in data/input/ to Markdown via docling."
    )
    parser.add_argument(
        "files",
        nargs="*",
        help=(
            "Specific PDF filenames (relative to data/input/) to convert. "
            "Defaults to every PDF in data/input/."
        ),
    )
    parser.add_argument(
        "--force-ocr",
        action="store_true",
        help=(
            "Discard any embedded text layer and re-OCR every page from "
            "the image instead. Use for documents with a known-corrupted "
            "embedded text layer -- see comment in _build_converter."
        ),
    )
    parser.add_argument(
        "--vision",
        action="store_true",
        help=(
            "Re-OCR every page with Apple Vision (macOS only, Spanish and "
            "English). Implies --force-ocr."
        ),
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Reconvert even if a _docling.md output already exists.",
    )
    args = parser.parse_args()

    if not INPUT_DIR.exists():
        print(f"Input directory not found: {INPUT_DIR}")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if args.files:
        pdfs = sorted(INPUT_DIR / name for name in args.files)
        missing = [pdf for pdf in pdfs if not pdf.exists()]
        if missing:
            for pdf in missing:
                print(f"Not found: {pdf}")
            return
    else:
        pdfs = sorted(INPUT_DIR.glob("*.pdf"))

    if not pdfs:
        print(f"No PDFs found in {INPUT_DIR}")
        return

    to_convert = pdfs if args.overwrite else [
        pdf for pdf in pdfs
        if not (OUTPUT_DIR / f"{pdf.stem}_docling.md").exists()
    ]

    if not to_convert:
        print(f"Nothing new -- all {len(pdfs)} PDF(s) already converted. Pass --overwrite to redo them.")
        return

    converter = _build_converter(force_ocr=args.force_ocr, vision=args.vision)
    for i, pdf in enumerate(to_convert, start=1):
        output_path = OUTPUT_DIR / f"{pdf.stem}_docling.md"
        print(f"[{i}/{len(to_convert)}] Converting {pdf.name} -> {output_path.name}")
        result = _convert_with_heartbeat(converter, pdf)
        output_path.write_text(_export_markdown(result.document), encoding="utf-8")

    print(f"Done. Converted {len(to_convert)} file(s).")


if __name__ == "__main__":
    main()
