from __future__ import annotations

import csv
from pathlib import Path


class TaxonAncestry:
    """
    Full-rank parent_term chain walker over the arthropoda.net taxon CSV.

    Unlike TaxonGazetteer (which only indexes genus/species rows for name
    matching), this loads every rank -- species up through order/class --
    keyed purely by term_name, so a matched genus or species can be
    climbed up to its family/order for tagging purposes. arthropoda.net's
    taxon pages only surface content tagged with their own exact term, so
    a bibliography entry needs every ancestor as its own tag, not just the
    leaf name.
    """

    def __init__(self, csv_path: Path) -> None:
        self._parents_by_name: dict[str, set[str]] = {}
        self._load(csv_path)

    def _load(self, csv_path: Path) -> None:
        with csv_path.open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                term_name = (row.get("term_name") or "").strip()
                if not term_name:
                    continue
                parent = (row.get("parent_term") or "").strip()
                key = term_name.lower()
                bucket = self._parents_by_name.setdefault(key, set())
                if parent:
                    bucket.add(parent)

    def known(self, term_name: str) -> bool:
        """
        True if `term_name` is itself already a term in the loaded CSV
        (regardless of whether it has a recorded parent) -- lets a caller
        tell an already-catalogued ancestor apart from one that would
        need its own new Drupal term created.
        """
        return bool(term_name) and term_name.lower() in self._parents_by_name

    def ancestors_of(self, term_name: str) -> list[str]:
        """
        Every ancestor of `term_name` (not including itself), climbing
        parent_term links to the root. A name with more than one recorded
        parent (a real homonym, e.g. a genus name reused in two unrelated
        families) contributes all of them -- for a tag surface,
        over-including a stray ancestor is far less harmful than silently
        dropping the real one.
        """
        if not term_name:
            return []

        seen = {term_name.lower()}
        collected: list[str] = []
        frontier = [term_name]
        while frontier:
            next_frontier = []
            for name in frontier:
                for parent in self._parents_by_name.get(name.lower(), ()):
                    if parent.lower() in seen:
                        continue
                    seen.add(parent.lower())
                    collected.append(parent)
                    next_frontier.append(parent)
            frontier = next_frontier
        return collected
