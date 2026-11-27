from __future__ import annotations

import csv
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path

from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein


class GazetteerMatchStatus(Enum):
    KNOWN = auto()           # exact match, unambiguous
    AMBIGUOUS = auto()       # exact match on name+rank, but 2+ distinct
                              # parent taxa -- a real homonym, not resolved
    POSSIBLE_MATCH = auto()  # fuzzy match above threshold, not exact
    NEW = auto()              # no match -- candidate for addition to the DB


@dataclass(slots=True)
class TaxonRecord:
    guid: str
    term_name: str
    authors: str | None
    rank: str | None
    parent_term: str | None
    nomenclatural_status: str | None


@dataclass(slots=True)
class GazetteerResult:
    status: GazetteerMatchStatus
    query: str
    matched_records: list[TaxonRecord] = field(default_factory=list)
    score: float | None = None  # only set for POSSIBLE_MATCH


class TaxonGazetteer:
    """
    Exact + fuzzy lookup against the arthropoda.net taxon CSV
    (hexapoda_main.csv). Used to tell whether a name the extractor found
    in a document is already in the database, a likely variant of
    something that is, or genuinely new.

    Coverage is uneven by design -- e.g. Coleoptera is very sparse in the
    current CSV -- so a NEW result is often the expected, useful outcome
    rather than a sign of a bad match.

    Homonyms: the same name+rank can legitimately belong to two different
    parent taxa (e.g. a genus name reused in two unrelated families).
    This is tracked explicitly -- all matching records are kept, and a
    collision across distinct parent_term values is reported as
    AMBIGUOUS rather than silently resolved to whichever row came first
    in the CSV.
    """

    FUZZY_THRESHOLD = 90.0  # rapidfuzz token_sort_ratio, 0-100
    # Every rank listed here must be loaded, or all its names come out as
    # NEW and get re-exported as duplicate terms (real bug: subspecies).
    _RANKS = ("genus", "species", "subspecies")

    def __init__(self, csv_path: Path) -> None:
        self._by_name_rank: dict[tuple[str, str], list[TaxonRecord]] = {}
        self._names_by_rank: dict[str, list[str]] = {
            rank: [] for rank in self._RANKS
        }

        self._load(csv_path)

    def _load(self, csv_path: Path) -> None:
        with csv_path.open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rank_raw = (row.get("rank_") or "").strip().lower()
                if rank_raw not in self._RANKS:
                    continue  # tribe/family etc. out of scope for now

                record = TaxonRecord(
                    guid=row.get("guid", ""),
                    term_name=(row.get("term_name") or "").strip(),
                    authors=(row.get("authors") or "").strip() or None,
                    rank=rank_raw,
                    parent_term=(row.get("parent_term") or "").strip() or None,
                    nomenclatural_status=(row.get("nomenclatural_status") or "").strip()
                    or None,
                )
                if not record.term_name:
                    continue

                key = (record.term_name.lower(), rank_raw)
                self._by_name_rank.setdefault(key, []).append(record)
                self._names_by_rank[rank_raw].append(record.term_name)

    def lookup(self, scientific_name: str, rank: str) -> GazetteerResult:
        rank = rank.lower()
        query_key = (scientific_name.lower(), rank)

        exact = self._by_name_rank.get(query_key)
        if exact:
            distinct_parents = {r.parent_term for r in exact}
            if len(distinct_parents) > 1:
                return GazetteerResult(
                    status=GazetteerMatchStatus.AMBIGUOUS,
                    query=scientific_name,
                    matched_records=exact,
                )
            return GazetteerResult(
                status=GazetteerMatchStatus.KNOWN,
                query=scientific_name,
                matched_records=exact[:1],
            )

        candidates = self._names_by_rank.get(rank, [])
        if rank == "subspecies":
            # Sibling trinomials share two words, so whole-name similarity
            # alone equates "exilis exilis" with "exilis debilis". A
            # variant spelling must also differ by one letter at most in
            # its final epithet.
            epithet = scientific_name.split()[-1].lower()
            candidates = [
                c
                for c in candidates
                if Levenshtein.distance(epithet, c.split()[-1].lower()) <= 1
            ]
        if not candidates:
            return GazetteerResult(GazetteerMatchStatus.NEW, scientific_name)

        best = process.extractOne(
            scientific_name, candidates, scorer=fuzz.token_sort_ratio
        )
        if best is not None and best[1] >= self.FUZZY_THRESHOLD:
            matched_name = best[0]
            records = self._by_name_rank[(matched_name.lower(), rank)]
            return GazetteerResult(
                status=GazetteerMatchStatus.POSSIBLE_MATCH,
                query=scientific_name,
                matched_records=records,
                score=best[1],
            )

        return GazetteerResult(GazetteerMatchStatus.NEW, scientific_name)
