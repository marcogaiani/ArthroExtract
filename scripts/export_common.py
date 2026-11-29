"""Shared plumbing for the export_*.py scripts that need the site snapshot."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator

from sherborn.exporters.site_snapshot import (
    DocumentReference,
    SiteSnapshot,
    load_document_references,
    resolve_reference,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"
SNAPSHOT_DIR = REPO_ROOT / "data" / "site"


def load_site() -> SiteSnapshot:
    try:
        return SiteSnapshot.load(SNAPSHOT_DIR)
    except FileNotFoundError:
        sys.exit(
            f"No site snapshot in {SNAPSHOT_DIR} -- run "
            "scripts/pull_site_snapshot.py first, so records already on the "
            "site aren't exported again."
        )


def claim_paths(suffix: str) -> list[Path]:
    # "*_claims.csv" also matches "*_venezuela_claims.csv".
    return sorted(
        p
        for p in DEFAULT_OUTPUT_DIR.glob(f"*{suffix}")
        if suffix == "_venezuela_claims.csv"
        or not p.name.endswith("_venezuela_claims.csv")
    )


def documents(
    paths: list[Path], suffix: str, site: SiteSnapshot
) -> Iterator[tuple[Path, str, DocumentReference]]:
    """
    (path, bibtex text, reference) for each `<document><suffix>` path that has
    a usable sibling .bib. A second copy of the same work is skipped.
    """
    pins = load_document_references()
    seen: dict[str, str] = {}  # reference key -> first file using it
    for path in paths:
        document = path.name[: -len(suffix)]
        bib_path = path.with_name(document + ".bib")
        if not bib_path.exists():
            print(f"warning: no .bib found for {path.name} -- skipping", file=sys.stderr)
            continue

        bibtex_text = bib_path.read_text(encoding="utf-8")
        reference = resolve_reference(document, bibtex_text, site, pins)
        if reference is None:
            print(
                f"warning: {bib_path.name} has no author+year+title and isn't "
                "on the site -- skipping",
                file=sys.stderr,
            )
            continue
        if reference.key in seen:
            print(
                f"warning: {path.name} is the same reference as "
                f"{seen[reference.key]} -- skipping as a duplicate",
                file=sys.stderr,
            )
            continue
        seen[reference.key] = path.name

        sharing = site.keys_citing(reference.citation_text)
        if len(sharing) > 1:
            print(
                f"warning: {len(sharing)} site references share the citation "
                f"text of {document} -- links could attach to the wrong one",
                file=sys.stderr,
            )
        yield path, bibtex_text, reference


def warn_unmatched_taxa(rows: list[dict], site: SiteSnapshot) -> None:
    """The feeds match taxa by name: report names that won't match one record."""
    names = sorted({row["taxon"] for row in rows})
    missing = [n for n in names if not site.has_taxon(n)]
    ambiguous = [n for n in names if len(site.taxa.get(n.lower(), [])) > 1]
    if missing:
        print(
            f"warning: {len(missing)} taxa are not on the site (import the "
            f"taxon feed first): {', '.join(missing)}",
            file=sys.stderr,
        )
    if ambiguous:
        print(
            f"warning: {len(ambiguous)} taxa have more than one record on the "
            f"site: {', '.join(ambiguous)}",
            file=sys.stderr,
        )
