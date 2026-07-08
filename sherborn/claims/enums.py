from __future__ import annotations

from enum import Enum


class ClaimType(str, Enum):
    """Types of claims produced by extractors."""

    METADATA = "metadata"
    TAXON = "taxon"
    PERSON = "person"
    LOCALITY = "locality"
    COLLECTION = "collection"
    TYPE_MATERIAL = "type_material"
    DISTRIBUTION = "distribution"
    REFERENCE = "reference"
    SEMANTIC_BLOCK = "semantic_block"


class ClaimMethod(str, Enum):
    """How the claim was generated."""

    RULES = "rules"
    LLM = "llm"
    HYBRID = "hybrid"
    MANUAL = "manual"


class ClaimStatus(str, Enum):
    """Current validation state."""

    PROPOSED = "proposed"
    VALIDATED = "validated"
    REJECTED = "rejected"
    CORRECTED = "corrected"
