from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4
from .enums import ClaimMethod, ClaimStatus, ClaimType

@dataclass(slots=True)
class Evidence:
    document_id: UUID
    node_id: UUID
    text: str
    page: int | None = None
    line: int | None = None

@dataclass(slots=True)
class Claim:
    id: UUID = field(default_factory=uuid4)
    claim_type: ClaimType = ClaimType.METADATA
    confidence: float = 1.0
    method: ClaimMethod = ClaimMethod.RULES
    status: ClaimStatus = ClaimStatus.PROPOSED
    extractor: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    evidence: list[Evidence] = field(default_factory=list)

@dataclass(slots=True)
class TaxonClaim(Claim):
    scientific_name: str = ""
    rank: str | None = None
    authorship: str | None = None
    year: int | None = None
    original_combination: bool | None = None
    parent_name: str | None = None
    # "synonym" when this name was found listed within another species'
    # synonymy block (parent_name then points at that species' currently
    # accepted name, not at a genus). None means normal treatment -- this
    # is not a claim that the name is the accepted/valid one.
    taxonomic_status: str | None = None
    claim_type: ClaimType = ClaimType.TAXON
    gazetteer_status: str | None = None   # "known" | "possible_match" | "new"
    gazetteer_match: str | None = None    # matched CSV term_name, if any
    gazetteer_score: float | None = None  # fuzzy score, only for possible_match
    # Venezuela occurrence flags -- None means the relevant section
    # wasn't found at all in the document (not "false"/absent).
    type_locality_text: str | None = None
    described_from_venezuela: bool | None = None
    material_examined_text: str | None = None
    material_examined_venezuela: bool | None = None
    distribution_text: str | None = None
    broad_distribution_venezuela: bool | None = None
    # "Literature record(s)" section -- citations of OTHER papers reporting
    # this species from a locality, distinct from this document's own
    # Material Examined. The primary evidence for "records to be confirmed"
    # / "erroneous records" tiered catalogues, where the species itself
    # wasn't examined firsthand in this document.
    literature_text: str | None = None
    literature_venezuela: bool | None = None
    synonymy_text: str | None = None
    # Every country the account records the taxon from, canonical spelling.
    countries: list[str] = field(default_factory=list)
    # Species only: subspecies in the same document whose Venezuela records
    # this species inherits. Kept as names so the claim stays traceable to
    # the accounts that actually carry the evidence.
    subspecies_venezuela: list[str] = field(default_factory=list)
    # "confirmed" | "unconfirmed" | "erroneous" -- some catalogues (e.g.
    # EJT-style regional checklists) explicitly split their species list
    # into tiers like this ("certainly present" / "records to be
    # confirmed" / "erroneous records"). None means the document has no
    # such tiering at all, not that reliability is unknown. Only set for
    # non-synonym species-rank claims -- see TaxonExtractor.
    venezuela_reliability: str | None = None
    # What THIS document itself contributed for this species -- e.g.
    # ["catalogue"], ["original_description"] -- distinct from the
    # embedded citation history (other papers cited within synonymy_text).
    document_roles: list[str] = field(default_factory=list)

@dataclass(slots=True)
class LocalityClaim(Claim):
    locality_text: str = ""
    country: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    claim_type: ClaimType = ClaimType.LOCALITY
