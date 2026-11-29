from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.document.markdown import MarkdownBuilder
from sherborn.extractors.taxon import TaxonExtractor
from sherborn.extractors.candidate_references import CandidateReferenceExtractor
from sherborn.taxonomy.gazetteer import TaxonGazetteer
from sherborn.taxonomy.name_corrections import load_name_corrections
from sherborn.bibliography.extractor import extract_doi, parse_citation_line
from sherborn.exporters.bibtex import build_bibtex_entry
from sherborn.bibliography.metadata_override import load_document_metadata

FIELDNAMES = [
    "scientific_name",
    "rank",
    "parent_name",
    "taxonomic_status",
    "authorship",
    "year_authorship",
    "original_combination",
    "mentions_venezuela",
    "venezuela_reliability",
    "described_from_venezuela",
    "type_locality_text",
    "material_examined_venezuela",
    "material_examined_text",
    "broad_distribution_venezuela",
    "distribution_text",
    "literature_venezuela",
    "literature_text",
    "subspecies_venezuela",
    "countries",
    "document_roles",
    "confidence",
    "gazetteer_status",
    "gazetteer_match",
    "gazetteer_score",
    "evidence_text",
]

CANDIDATE_FIELDNAMES = ["authors_raw", "year", "role", "cited_species", "n_species"]


def _mentions_venezuela(claim) -> bool:
    # "erroneous" means the authors explicitly refute the record -- never
    # a real Venezuela mention, even though the nearby text discussing why
    # it's refuted still says "Venezuela" a lot. "unconfirmed" (e.g. a
    # "records to be confirmed" section) is different: it's a real,
    # deliberately-flagged record worth keeping visible, just not as
    # certain as "confirmed" -- both stay in venezuela_claims.csv,
    # distinguished by the venezuela_reliability column rather than one
    # being silently dropped.
    if claim.venezuela_reliability == "erroneous":
        return False
    return bool(
        claim.described_from_venezuela
        or claim.material_examined_venezuela
        or claim.broad_distribution_venezuela
        or claim.literature_venezuela
        or claim.subspecies_venezuela
    )


def _claim_row(claim) -> dict:
    return {
        "scientific_name": claim.scientific_name,
        "rank": claim.rank,
        "parent_name": claim.parent_name,
        "taxonomic_status": claim.taxonomic_status,
        "authorship": claim.authorship,
        "year_authorship": claim.year,
        "original_combination": claim.original_combination,
        "mentions_venezuela": _mentions_venezuela(claim),
        "venezuela_reliability": claim.venezuela_reliability,
        "described_from_venezuela": claim.described_from_venezuela,
        "type_locality_text": claim.type_locality_text,
        "material_examined_venezuela": claim.material_examined_venezuela,
        "material_examined_text": claim.material_examined_text,
        "broad_distribution_venezuela": claim.broad_distribution_venezuela,
        "distribution_text": claim.distribution_text,
        "literature_venezuela": claim.literature_venezuela,
        "literature_text": claim.literature_text,
        "subspecies_venezuela": "; ".join(claim.subspecies_venezuela),
        "countries": "; ".join(claim.countries),
        "document_roles": "; ".join(claim.document_roles),
        "confidence": claim.confidence,
        "gazetteer_status": claim.gazetteer_status,
        "gazetteer_match": claim.gazetteer_match,
        "gazetteer_score": claim.gazetteer_score,
        "evidence_text": claim.evidence[0].text if claim.evidence else "",
    }


def main() -> None:
    if len(sys.argv) != 4:
        print("Usage:")
        print("    python scripts/export_taxon_claims.py <markdown_file> <taxon_csv> <output_prefix>")
        print(
            "Writes <output_prefix>_claims.csv, "
            "<output_prefix>_venezuela_claims.csv, "
            "<output_prefix>.bib, and "
            "<output_prefix>_candidate_references.csv"
        )
        sys.exit(1)

    markdown_path = Path(sys.argv[1])
    taxon_csv_path = Path(sys.argv[2])
    output_prefix = Path(sys.argv[3])

    raw_text = markdown_path.read_text(encoding="utf-8")
    doi = extract_doi(raw_text)
    citation = parse_citation_line(raw_text)

    document_title = citation["title"] if citation else None
    document_year = citation["year"] if citation else None
    # Author surname matching for the original_description override is
    # best-effort against the parsed citation-line author string -- split
    # crudely on common separators. Journal-specific formatting means this
    # may need adjustment per document; not a general solution yet.
    document_authors: list[str] = []
    if citation and citation["authors"]:
        import re

        document_authors = [
            a.strip() for a in re.split(r",|&", citation["authors"]) if a.strip()
        ]

    print(f"DOI: {doi}")
    print(f"Title: {document_title}")
    print(f"Year: {document_year}")
    print(f"Authors (parsed): {document_authors}")
    print()

    document = MarkdownBuilder().build(markdown_path)

    gazetteer = TaxonGazetteer(taxon_csv_path)
    extractor = TaxonExtractor(
        gazetteer=gazetteer,
        document_title=document_title,
        document_authors=document_authors,
        document_year=document_year,
        name_corrections=load_name_corrections(),
    )
    claims = extractor.extract(document)

    claims_path = output_prefix.with_name(output_prefix.name + "_claims.csv")
    with claims_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for claim in claims:
            writer.writerow(_claim_row(claim))
    print(f"Wrote {len(claims)} claims to {claims_path}")

    # Full monographs can carry thousands of names for one Venezuela
    # record -- a second, filtered file keeps the arthropoda.net-relevant
    # subset easy to review without discarding the full backbone data.
    venezuela_claims = [c for c in claims if _mentions_venezuela(c)]
    venezuela_path = output_prefix.with_name(output_prefix.name + "_venezuela_claims.csv")
    with venezuela_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for claim in venezuela_claims:
            writer.writerow(_claim_row(claim))
    print(f"Wrote {len(venezuela_claims)} Venezuela-flagged claims to {venezuela_path}")

    # Every distinct taxon in the document, not just the Venezuela-flagged
    # subset -- so a name added to Drupal's taxonomy later still links
    # back to this paper via keyword match without reprocessing it.
    keywords = sorted({c.scientific_name for c in claims if c.scientific_name})
    bibtex_entry = build_bibtex_entry(
        doi=doi,
        citation=citation,
        keywords=keywords,
        fallback_key=output_prefix.name,
        override=load_document_metadata().get(output_prefix.name),
    )
    bibtex_path = output_prefix.with_name(output_prefix.name + ".bib")
    bibtex_path.write_text(bibtex_entry, encoding="utf-8")
    print(f"Wrote bibliography with {len(keywords)} keywords to {bibtex_path}")

    candidates = CandidateReferenceExtractor().extract(claims)
    candidates_path = output_prefix.with_name(
        output_prefix.name + "_candidate_references.csv"
    )
    with candidates_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CANDIDATE_FIELDNAMES)
        writer.writeheader()
        for c in sorted(candidates, key=lambda c: -len(c.cited_species)):
            writer.writerow(
                {
                    "authors_raw": c.authors_raw,
                    "year": c.year,
                    "role": c.role,
                    "cited_species": "; ".join(c.cited_species),
                    "n_species": len(c.cited_species),
                }
            )
    print(f"Wrote {len(candidates)} candidate references to {candidates_path}")


if __name__ == "__main__":
    main()

