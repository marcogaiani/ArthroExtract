from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

# Matches "-Author(s) Year: page(s) (role)." style entries within a
# species' synonymy/citation-history text, e.g.:
#   "Vaz-de-Mello et al. 2011a: 4, 8 (key)"
#   "Solís &amp; Kohlmann 2012: 2 (checklist for Costa Rica)"
#
# Known gap: same-author continuation citations that omit the author name
# on a repeat (e.g. "Erichson 1843: 189 (list); 1847b: 761 (cited)") only
# capture the first; the second is missed since no name precedes it. This
# is a discovery list, not authoritative bibliographic data -- acceptable
# for now, worth revisiting if it undercounts noticeably in practice.
_CITATION_RE = re.compile(
    r"([A-ZÀ-ÿ][A-Za-zÀ-ÿ'\-]+(?:\s*(?:&amp;|&|et\s+al\.?)\s*"
    r"(?:[A-ZÀ-ÿ][A-Za-zÀ-ÿ'\-]*)?)?)[,\s]+"
    r"(\d{4}[a-z]?)\s*:\s*"
    r"([\d,\s\-]+)\s*"
    r"\(([^)]+)\)"
)


@dataclass(slots=True)
class CandidateReference:
    authors_raw: str
    year: str
    role: str
    cited_species: list[str] = field(default_factory=list)


class CandidateReferenceExtractor:
    """
    Mines the literature citations embedded within each Venezuela-flagged
    species' synonymy/citation-history text (TaxonClaim.synonymy_text) into
    a deduplicated discovery list: candidate papers worth tracking down and
    converting to .md for future harvesting.

    This does NOT resolve these citations against the existing bibliography
    database, and does not attempt full Tier 2 (per-citation role
    extraction into the site's own reference records) -- it only surfaces
    "this paper cites Author Year, doing X, for these species" as raw
    material for you to triage.
    """

    def extract(self, claims: list) -> list[CandidateReference]:
        by_key: dict[tuple[str, str, str], CandidateReference] = {}

        for claim in claims:
            if not getattr(claim, "synonymy_text", None):
                continue
            if claim.confidence != 1.0:
                continue  # skip INCOMPLETE fragments -- not real species names
            any_venezuela = any(
                (
                    claim.described_from_venezuela,
                    claim.material_examined_venezuela,
                    claim.broad_distribution_venezuela,
                )
            )
            if not any_venezuela:
                continue

            text = html.unescape(claim.synonymy_text)
            for authors_raw, year, _pages, role in _CITATION_RE.findall(text):
                authors_clean = re.sub(r"\s+", " ", authors_raw).strip()
                role_clean = re.sub(r"\s+", " ", role).strip()
                key = (authors_clean.lower(), year, role_clean.lower())

                if key not in by_key:
                    by_key[key] = CandidateReference(
                        authors_raw=authors_clean, year=year, role=role_clean
                    )
                by_key[key].cited_species.append(claim.scientific_name)

        return list(by_key.values())
