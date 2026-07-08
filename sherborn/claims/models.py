from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4

from .enums import ClaimMethod, ClaimStatus, ClaimType


# ============================================================
# Evidence
# ============================================================

@dataclass(slots=True)
class Evidence:
    """
    Evidence supporting a claim.

    Points at a specific node by its stable id (Node.id), not by list
    position -- node order can shift on reparse, which would silently
    break a position-based reference.
    """

    document_id: UUID
    node_id: UUID
    text: str
    page: int | None = None
    line: int | None = None


# ============================================================
# Base Claim
# ============================================================

@dataclass(slots=True)
class Claim:
    """
    Base class for every extracted claim.
    """

    id: UUID = field(default_factory=uuid4)
    claim_type: ClaimType = ClaimType.METADATA
    confidence: float = 1.0
    method: ClaimMethod = ClaimMethod.RULES
    status: ClaimStatus = ClaimStatus.PROPOSED
    extractor: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    evidence: list[Evidence] = field(default_factory=list)


# ============================================================
# Typed claims
# ============================================================
# Claim alone has nowhere to put the actual extracted content --
# it can say *that* something is a TAXON claim but not *what* the
# taxon is. Mirror the Node/Heading/Paragraph pattern from
# document/models.py: one subclass per ClaimType, added as its
# extractor gets built. Don't pre-build empty ones for types you
# haven't started on yet -- these two are the pattern to copy.

@dataclass(slots=True)
class TaxonClaim(Claim):
    scientific_name: str = ""
    rank: str | None = None
    authorship: str | None = None
    claim_type: ClaimType = ClaimType.TAXON


@dataclass(slots=True)
class LocalityClaim(Claim):
    locality_text: str = ""
    country: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    claim_type: ClaimType = ClaimType.LOCALITY
