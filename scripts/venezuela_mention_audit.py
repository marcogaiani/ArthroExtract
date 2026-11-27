from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.document.markdown import MarkdownBuilder
from sherborn.document.models import BulletList, Document, Heading, Paragraph
from sherborn.extractors.taxon import (
    TaxonExtractor,
    TaxonHeadingClassifier,
    TaxonNameKind,
    _build_scientific_name,
)

FIELDNAMES = [
    "flag_reason",
    "nearest_taxon_name",
    "venezuela_context",
    "claim_venezuela_reliability",
]


def _mentions_venezuela(claim) -> bool:
    # Mirrors scripts/export_taxon_claims.py's _mentions_venezuela.
    # Duplicated rather than imported -- scripts/ isn't a package -- so
    # keep both in sync if the reliability-tier rule changes.
    if claim.venezuela_reliability == "erroneous":
        return False
    return bool(
        claim.described_from_venezuela
        or claim.material_examined_venezuela
        or claim.broad_distribution_venezuela
        or claim.literature_venezuela
        or claim.subspecies_venezuela
    )


def _node_text(node) -> str | None:
    if isinstance(node, Heading):
        return node.text
    if isinstance(node, Paragraph):
        return node.text
    if isinstance(node, BulletList):
        return " ".join(node.items)
    return None


def audit(document: Document, claims: list) -> list[dict]:
    """
    Marco's manual review method as a script: for every node whose text
    contains the literal word "Venezuela", walk backward through the
    document to the nearest node that looks like a taxon name (genus or
    species) -- independent of the pipeline's own forward, section-aware
    parse (heading -> scan forward for content). Doesn't need to
    recognize section headings or block boundaries at all, so it's a
    complementary signal much less likely to silently miss a species than
    the forward parse -- see docs/roadmap.md, "Reverse Venezuela-mention
    audit" (2026-07-22 session).

    Flags any such taxon with no matching claim at all, or with a claim
    that isn't itself counted as a Venezuela mention. Both cases are
    exactly what the forward parse could get wrong (an unrecognized
    section label, a block boundary cut off too early, etc.) -- this is
    a review list, not a correction: some flags will be false positives
    (e.g. "Venezuela" in an author affiliation or a Discussion aside
    about a different species), since nothing here filters by section.
    """
    classifier = TaxonHeadingClassifier()
    texts = [_node_text(node) for node in document.nodes]

    claims_by_name: dict[str, list] = {}
    for claim in claims:
        claims_by_name.setdefault(claim.scientific_name, []).append(claim)

    flags: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for i, text in enumerate(texts):
        if not text or "Venezuela" not in text:
            continue

        nearest_name = None
        for j in range(i, -1, -1):
            candidate_text = texts[j]
            if not candidate_text:
                continue
            classified = classifier.classify(candidate_text)
            if classified.kind in (TaxonNameKind.GENUS, TaxonNameKind.SPECIES):
                nearest_name = _build_scientific_name(classified)
                break

        if nearest_name is None:
            continue  # no taxon name found anywhere above -- front matter, etc.

        key = (nearest_name, text.strip())
        if key in seen:
            continue
        seen.add(key)

        matching_claims = claims_by_name.get(nearest_name, [])
        if not matching_claims:
            flags.append(
                {
                    "flag_reason": "no_matching_claim",
                    "nearest_taxon_name": nearest_name,
                    "venezuela_context": text.strip(),
                    "claim_venezuela_reliability": None,
                }
            )
            continue

        if not any(_mentions_venezuela(c) for c in matching_claims):
            flags.append(
                {
                    "flag_reason": "claim_not_flagged_venezuela",
                    "nearest_taxon_name": nearest_name,
                    "venezuela_context": text.strip(),
                    "claim_venezuela_reliability": matching_claims[0].venezuela_reliability,
                }
            )

    return flags


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage:")
        print("    python scripts/venezuela_mention_audit.py <markdown_file> <output_csv>")
        sys.exit(1)

    markdown_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    document = MarkdownBuilder().build(markdown_path)
    claims = TaxonExtractor().extract(document)
    flags = audit(document, claims)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for flag in flags:
            writer.writerow(flag)

    total_mentions = sum(1 for t in (_node_text(n) for n in document.nodes) if t and "Venezuela" in t)
    print(f"{total_mentions} nodes mention 'Venezuela'")
    print(f"{len(flags)} flagged for review, written to {output_path}")


if __name__ == "__main__":
    main()
