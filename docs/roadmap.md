# Sherborn — Roadmap

This roadmap distinguishes between what's **built**, what's **decided but not
built**, and what's **an idea raised in conversation but never designed**. Earlier
project history lived only in chat sessions (first ChatGPT, then Claude); this
file is the first attempt to pin it down in the repo instead.

## Phase 1 — Core pipeline (in progress)

The priority. Nothing in Phase 2+ should start until a document can go end-to-end
through this list on real data.

- [x] PDF -> Markdown conversion (docling confirmed as the converter of choice —
      produces real headings, clean paragraphs, and usable tables, a clear
      upgrade over MarkItDown/plain-text extraction tried earlier)
- [x] Document model + Markdown lexer/builder (`sherborn/document/`)
- [x] Claims model with evidence tracking (`sherborn/claims/`)
- [x] Taxon extractor — genus/species/"new species" classification from
      headings and paragraphs, multilingual section detection (Material
      Examined / Distribution / Type Locality), Venezuela-occurrence flagging
      (`sherborn/extractors/taxon.py`)
- [x] Taxonomy gazetteer — exact + fuzzy (rapidfuzz) matching against a taxon
      CSV, with homonym/ambiguity handling (`sherborn/taxonomy/gazetteer.py`)
- [x] Bibliography extraction — DOI/citation parsing, document-role
      classification (`sherborn/bibliography/`)
- [x] CSV export script wiring the above into one run
      (`scripts/export_taxon_claims.py`)
- [x] **Taxon reference CSV** — `data/taxonomy/venezuela_taxa.csv` (~21,700
      rows: ~14,500 species, ~4,000 genera), gitignored-adjacent but tracked
      since it's curated reference data, not raw copyrighted source. Pipeline
      confirmed running end-to-end against it as of 2026-07-19 across all 5
      converted documents in `data/md/`.
- [ ] Validation step — claims currently have a `status` field
      (`PROPOSED`/etc.) but no actual review/validation workflow exists
- [ ] LLM-assisted extraction layer (`sherborn/llm/`) — currently an empty
      stub; whether/how an LLM is used alongside the rule-based extractors is
      still an open design question, not a decision
- [x] BibTeX exporter (`sherborn/exporters/bibtex.py`) — one `.bib` entry per
      document, authoritative metadata via DOI content negotiation
      (`fetch_bibtex_from_doi`, previously written but unused) with a
      `keywords` field listing every taxon extracted from that document.
      This is the taxon-to-bibliography link for the Drupal import.
- [x] Drupal bibliography-node export (`sherborn/exporters/drupal_bibliography.py`,
      `scripts/export_drupal_bibliography.py`) — one row per document in
      Zotero's own CSV export shape (same 87 columns, BOM, full quoting),
      matching the format arthropoda.net's Drupal import already consumes.
      `Manual Tags` is the taxon-to-bibliography link: every claim's
      scientific name plus its full ancestor chain (genus -> family ->
      order -> ...), walked via a new `sherborn/taxonomy/ancestry.py`
      (a parent_term-chain index over all ranks in `venezuela_taxa.csv`,
      unlike `TaxonGazetteer`'s genus/species-only index) — required
      because a taxon page only surfaces references tagged with its own
      exact term, confirmed against a real sample row from Marco's Zotero
      library. Sourced from each document's already-generated `.bib` /
      `_claims.csv` rather than re-running extraction or re-hitting the
      network. Added `parse_bibtex_entry()` (brace-depth aware, not
      comma-split) to `sherborn/bibliography/extractor.py` to read those
      `.bib` fields back out, after a real Crossref-negotiated record
      (`1137_Leavengood_2025.bib`) surfaced a citekey containing an
      unescaped comma that broke a naive first-comma split. The batch
      script dedupes by a deterministic DOI-derived Key, since the
      `scarabaeidae`/`2677-Article_Text` duplicate-conversion pair noted
      below would otherwise produce two identical bibliography rows.
      Not yet run against a live arthropoda.net import to confirm the
      Manual Tags -> taxon-page linkage actually works end-to-end.
- [x] Drupal taxonomy-term export (`sherborn/exporters/drupal_taxonomy.py`,
      `scripts/export_drupal_taxonomy.py`) — new-taxon rows only
      (`gazetteer_status == "new"`); existed in the working tree from an
      earlier session (never committed or written up here) until fixed
      and committed 2026-07-30. **Real bug found via Marco's manual
      review of `drupal_import_trial.csv`:** `build_drupal_rows()` only
      filtered on `gazetteer_status == "new"`, with no check at all for
      whether the claim actually mentions Venezuela. `1137_Leavengood_2025`
      (a South American Coreidae paper with new country records for
      Peru/Paraguay/French Guiana, zero Venezuela content anywhere in the
      text) was proposing `Acidomeria cincticornis`, `Vilga serrulata`,
      and three bare tribe headings as new arthropoda.net taxonomy terms
      purely because they weren't already in `venezuela_taxa.csv` --
      confirmed by grepping the source markdown directly (no "Venezuela"
      string anywhere in the document body, only inside one Literature
      Cited entry for an unrelated paper). Fixed by requiring
      `mentions_venezuela == "True"` alongside `gazetteer_status ==
      "new"`. The same gap existed in `build_manual_tags()` (bibliography
      exporter, above) -- fixed the same way, so a non-Venezuela document
      now exports its bibliography row with zero Manual Tags rather than
      tagging it with every extracted taxon regardless of relevance.
      Net effect on the 9-document corpus: 153 new-taxon rows (down from
      an unfiltered count that included non-Venezuela noise);
      `1137_Leavengood_2025`'s bibliography row went from 18 tags to 0.
- [x] Ancestor backfill for `build_drupal_rows()` (2026-07-31) — a
      minimum-viable Drupal import needs every new taxon's `parent_term`
      to resolve to *something*, but a qualifying species' own genus
      claim row was routinely dropped: the genus heading itself almost
      never carries Venezuela locality text, so it failed the
      `mentions_venezuela` filter on its own even though a species under
      it passed. `build_drupal_rows()` now takes a `TaxonAncestry`
      (already built for the bibliography exporter, see above) and, for
      each qualifying claim, checks whether its `parent_name` already
      exists in `venezuela_taxa.csv`; if not, it pulls in that parent's
      own claim row (inherited, regardless of that row's own
      `mentions_venezuela`/`gazetteer_status`), recursing as many ranks
      as the claims data supports (genus -> tribe -> family -> ...,
      cycle-guarded). If a `parent_name` has neither an existing
      arthropoda.net term nor a claim row to pull in, it's reported to
      stderr instead of silently exporting a species whose parent won't
      resolve on import. Net effect on the 10-document corpus: 153 -> 181
      new-taxon rows (28 previously-missing genera pulled in); 4 residual
      cases (e.g. `Australambrysus`, `Carvalhoiella`) are new-to-site
      genera with no genus-level claim row anywhere in the corpus at all
      (the extractor never emitted one) -- those still need a manual
      family/order lookup (source paper or an external backbone like
      GBIF/Catalogue of Life) before import, since no rule-based
      extractor currently produces family/order claims. `TaxonAncestry`
      gained a `known()` method (presence check independent of
      `ancestors_of()`, which returns nothing for a root taxon with no
      recorded parent).
- [x] `guid_parent` column added to the Drupal taxonomy export (2026-08-01)
      — **found by Marco via a real test import into arthropoda.net:**
      `parent_term` (a name) isn't enough on its own; the site's
      taxon-page Views filter reads the parent's GUID straight out of the
      URL, so a missing `guid_parent` breaks that filtering even though
      the term itself imports fine. Every row now gets one, resolved
      either from `TaxonAncestry.guid_of()` (new method, reads the `guid`
      column already in `venezuela_taxa.csv`, for an already-existing
      ancestor) or from the `term_guid` freshly generated for that
      ancestor's own row earlier in the same batch (rows are emitted
      parent-before-child, so this is always populated by the time a
      child needs it). A parent present in `venezuela_taxa.csv` with a
      blank guid cell, or a homonym with more than one distinct GUID on
      record, resolves to nothing and is reported to stderr separately
      from the existing "no claim data of its own" warning, since it's a
      different failure mode (bad reference data vs. a genuinely
      unresolvable chain). Verified against the real 10-document corpus:
      all 181 rows got a correct `guid_parent` except the same 4 already
      known to be unresolvable.
- [x] Extractor now captures Family/Subfamily/Tribe ancestor context for
      genus claims (2026-08-01) — **found by Marco via the real
      arthropoda.net test import:** the 4 unresolvable genera above
      (`Australambrysus`, `Carvalhoiella`, `Isocopris`, `Paratrephes`)
      weren't just missing GUIDs, they were importing as orphans at the
      root of the classification tree, since no genus-level claim
      existed for them at all. Traced each one to its real source-
      document heading: `Canejoetal2026AnewspeciesofTenagobia_docling.md`
      has real `## Naucoridae` / `## Ambrysinae` / `## Helotrephidae` /
      `## Neotrephinae` section headings, but `TaxonHeadingClassifier`
      only recognized suprageneric headings *with* an author/year
      attached (`_BARE_SUPRASPECIFIC_RE`) — a bare "## Naucoridae" with
      nothing else on the line was invisible, falling through as
      NOT_A_TAXON. `scarabaeidae_docling.md` is a different case again:
      it never repeats "Scarabaeidae"/"Scarabaeinae" as an in-body
      heading at all, stating its whole taxonomic scope once, in the
      title's "(Coleoptera: Scarabaeidae: Scarabaeinae)" parenthetical.
      Fixed in `sherborn/extractors/taxon.py`:
      - `_BARE_SUPRAGENERIC_NO_AUTHOR_RE` recognizes a bare heading with
        nothing but a name ending in a real ICZN family-group suffix
        (-idae/-inae/-ini/-oidea) — safe with no author/year at all
        since that suffix convention doesn't collide with anything else
        a heading could be.
      - `TaxonExtractor.extract()` now tracks `current_suprageneric`
        (superfamily/family/subfamily/tribe, coarse to fine) as it walks
        headings in document order, resetting finer ranks whenever a
        coarser one changes (`_reset_finer_ranks`/`_coarser_parent`/
        `_narrowest_parent`). A genus's parent_name is now this tracked
        context instead of always `None`.
      - A genus whose *only* appearance in a document is embedded in a
        species heading (no standalone banner of its own -- the Canejo
        paper's convention for e.g. `Australambrysus`) gets an implicit
        genus claim synthesized on first encounter
        (`_build_implicit_ancestor_claim`, confidence 0.5, distinct
        `extractor="TaxonExtractor.implicit_ancestor"` tag, deduped via
        `seen_genus_names` so a second species under the same genus
        doesn't duplicate it).
      - `_suprageneric_from_title()` seeds `current_suprageneric` from a
        title's parenthetical scope (`scarabaeidae_docling.md`'s case),
        only trusting the family/subfamily positions when their own
        suffix actually matches the claimed rank.
      Net effect on the 10-document corpus: the taxonomy export grew
      181 -> 190 rows (4 genera + 3 subfamilies + 2 families added,
      zero species rows changed) and the 4 stderr warnings dropped to
      zero. `Helotrephidae` and `Scarabaeidae` land as new root-level
      Family terms (blank guid_parent) since Order isn't tracked -- no
      safe suffix convention exists to detect order names the way
      family-group suffixes do, so that's an accepted residual, not a
      bug. **Caveat found while verifying, per
      [[sherborn_verification_discipline]]-style checking rather than
      trusting the regex match alone:** in the same document, `##
      Hydrometrinae` is followed directly by four `Rhagovelia` species
      headings with no intervening family heading -- but Rhagovelia's
      real family is Veliidae, not Hydrometridae. Grepping the source
      markdown confirms there is no "## Veliidae" heading anywhere in
      the document at all -- a genuine docling heading-loss gap (same
      class of bug as the ligature/heading issues fixed earlier this
      project), not a defect in the new tracking logic, which faithfully
      reflects the heading structure actually present. Confirmed inert
      for the real export: `Rhagovelia`/`Hydrometra` are already-known
      arthropoda.net genera with their own correct family placement
      already on file, so `ancestry.known()` stops the ancestor climb
      before ever consulting the synthesized (wrong) parent_name; the
      one new-to-backbone case (`Appasus quadrivittatus`) isn't
      Venezuela-relevant in this document, so it never enters the
      ancestor-climbing path at all. Worth remembering for any *future*
      document where a genus this happens to is both new-to-backbone
      *and* Venezuela-relevant -- that combination would need a manual
      check of the actual heading sequence before trusting the export.
      New test file `tests/test_taxon_extractor.py` (8 cases) — the
      first extractor tests in the repo; the extractor and gazetteer
      modules noted as untested just above are now partially covered.
- [x] New 18-document Separata batch (1969-1978, Bechyné/Springlová de
      Bechyné, different journals) converted and extracted; six real
      classifier gaps found and fixed via Marco's manual review of the
      output, on top of an earlier same-day pass (corrupted-text-layer
      re-OCR via `--force-ocr`, "n. sp." marker support, an initial
      `_ALLCAPS_SPECIES_RE`/`_LEADING_ARTIFACT_RE` for small-caps
      typesetting and marginal OCR glyphs -- see `convert_new_pdfs.py`
      and git history for that part):
      - **`_ALLCAPS_SPECIES_RE` false positive** -- its trailing
        author/year group was optional, so a bare two-all-caps-word
        heading with nothing else on the line (front-matter noise like
        "ZOOLOGISCHEN STAATSSAMMLUNG", a journal's own name, or a French
        "INDICATION BIBLIOGRAPHIQUE" section heading) matched as an
        INCOMPLETE species. Made the group mandatory -- every real match
        this regex is actually reached for already carries some author
        citation, so nothing legitimate was lost (confirmed against the
        full corpus re-diff).
      - **Implicit-genus-synthesis compounding that false positive** --
        once a bogus INCOMPLETE species existed, `TaxonExtractor` (see
        the ancestor-backfill entry above) synthesized a bogus "new
        genus" claim from it too. Restricted synthesis to real
        SPECIES-kind matches only, never INCOMPLETE fragments.
      - **Bare-hyphen species epithet** -- `[a-zëïöäüÀ-ÿ\-]+` allowed a
        species group to be satisfied by a lone "-", so a
        docling-split distribution-list fragment ("Colombia -" from
        "Colombia - Venezuela") matched as genus="Colombia"
        species="-" and became a bogus synonym claim. Every species
        character class in the file now requires a real leading letter.
      - **`_LEADING_ARTIFACT_RE` too narrow** -- the OCR'd marginal status
        glyph (see the original entry) turned out to render as a much
        wider set of single characters than `[A-Z]`/`*`/`&`: a bare digit
        with no period (distinct from a real numbered section heading
        like "2. Habrophorini...", which keeps its period), a lowercase
        letter, and several typographic symbols (×, ‹, ›, ·, ~, +, and
        "<" from an unescaped "&lt;"). Nearly every heading in
        `1975_Separata_189_docling.md` carried one of these, hiding
        dozens of species. Widened the character class; the existing
        "Genus species" lookahead remains the sole safety net.
      - **No "Type locality:"-style label at all** -- the whole
        Bechyné/Springlová de Bechyné corpus (French and Spanish alike)
        states the type locality as the account's first sentence,
        completely unlabeled ("Venezuela, Monagas: Caripe,
        12-IX-1965..."), a third convention alongside the
        labeled-section and inline-"Label:" ones already handled. Added
        `_BARE_LOCALITY_RE` as a fallback in `_apply_venezuela_flags`
        when the labeled regex finds nothing, anchored to the literal
        word "Venezuela" at the very start of the block. This alone took
        several documents' `venezuela_claims.csv` from completely empty
        to correct.
      - **Trinomial/subspecies support** (the "still open" roadmap item
        from Phase 1) -- added `_NEW_SUBSPECIES_RE` for the
        "Genus species subspecies n. subsp./nov. subsp." shape, a
        `rank="subspecies"` on `TaxonClaim`, and ancestor synthesis for a
        subspecies whose binomial has no claim of its own (parented to
        the species, not the bare genus, matching the arthropoda.net
        master vocabulary's own convention -- see
        `sherborn/taxonomy/parent_guid_resolver.py`). `drupal_taxonomy.py`'s
        `_RANK_ORDER`/`_RANK_DISPLAY` gained a "subspecies" entry.
        Deliberately does NOT handle the corpus's OTHER subspecies
        convention -- an abbreviated-genus trinomial embedded inside a
        numbered bullet-list item rather than its own heading (e.g. "*
        1. H. avila selene: ...") -- that needs bullet-list-aware parsing
        and abbreviated-genus expansion, a materially bigger feature;
        left as a known, documented gap.
      - **Subspecies claims never scanned for Venezuela evidence** --
        found only after the above went in and zero subspecies rows
        showed up in any `_venezuela_claims.csv` or the Drupal export:
        `_apply_venezuela_flags`'s call site was gated to
        `claim.rank == "species"`, so `mentions_venezuela` stayed False
        for every subspecies unconditionally, no matter what its account
        said. Gated to `("species", "subspecies")` instead.
      Net effect on the full 28-document corpus (10 original + 18
      Separata): re-diffed every document's claim set per this file's
      own working-principle above. All 10 original documents unchanged
      except `Canejoetal2026AnewspeciesofTenagobia`, which lost exactly
      one row (a low-confidence synthesized "Ranatra" genus claim for an
      INCOMPLETE, non-Venezuela Madagascar mention -- confirmed inert,
      not a real loss). The Separata batch gained dozens of species and
      subspecies claims and went from effectively zero Venezuela records
      across 18 documents to real, correct ones; the Drupal taxonomy
      export grew to 207 rows (163 species, 33 genera, 6 subspecies, 3
      subfamilies, 2 families) with zero unresolved `guid_parent` gaps.
      Two of the specific species Marco flagged (`Coroicona ahena`,
      `Dinaltica saucipes`) are still missing from `venezuela_claims.csv`
      -- traced to genuine OCR corruption on those two pages (the text
      after their headings never cleanly states "Venezuela" at all,
      unlike every other account checked), a data-quality problem, not a
      classifier gap. `tests/test_taxon_extractor.py` grew from 8 to 20
      cases.
- [x] Test coverage — `tests/test_ancestry.py`, `tests/test_drupal_bibliography.py`,
      and `tests/test_drupal_taxonomy.py` (24 cases total) are the first
      tests in the repo; `pytest` had to be installed into `.venv` to run
      them (it wasn't, despite being pinned in `requirements.txt`).
      Extractor and gazetteer modules are still untested.
- [x] Manual bibliographic metadata sidecar (`data/metadata/document_metadata.csv`,
      `sherborn/bibliography/metadata_override.py`) — the 18 Separata reprints
      (1969-78) have no DOI, so their `.bib` had only keywords, no title/year;
      the bibliography, references and geography exports silently dropped them.
      `export_taxon_claims.py` now looks up each document by output prefix and
      `build_bibtex_entry(override=...)` builds a full entry from it. Rows are
      drafted from each paper's own heading text with `verified=no`: journal/
      volume/pages are blank where the extracted text doesn't show them.
      `12-Morales-3241` and `cPcNLPnxTj3SNpMvfLBSvWb` (Antiteuchus) still need
      year/journal filled in. Net effect: taxon_references 167 -> 305 rows,
      geography 808 -> 844, taxonomy 207 rows.
- **Separately noticed, not yet fixed:** `TaxonClaim.venezuela_reliability`
      defaults to `"confirmed"` for every species claim regardless of
      whether that claim mentions Venezuela at all (`current_reliability
      = "confirmed"` in `sherborn/extractors/taxon.py`, intended only for
      documents that use the tiered "certainly present"/"unconfirmed"/
      "erroneous" convention). For `1137_Leavengood_2025`, every species
      claim shows `venezuela_reliability=confirmed` alongside
      `mentions_venezuela=False` -- self-contradictory if read in
      isolation. Didn't cause the bug above (`mentions_venezuela` is
      computed independently from the four venezuela evidence flags, not
      from this field), but worth a dedicated look before trusting
      `venezuela_reliability` as a signal on its own.

### First end-to-end run — findings (2026-07-19)

- Gazetteer exact/fuzzy matching confirmed working correctly where the CSV
  has coverage (e.g. `12-Morales-3241` and `Belostoma_zecai`, both
  Heteroptera, returned real `known`/`possible_match` hits).
- The Scarabaeidae/dung-beetle catalogue (202 claims) came back almost
  entirely `gazetteer_status: new` — this is correct, not a bug:
  `venezuela_taxa.csv` currently has zero Coleoptera entries at all (it's
  dominated by Lepidoptera, Heteroptera, Auchenorrhyncha, and Odonata).
  Coleoptera coverage is a data gap, not an extraction gap — relevant if a
  GBIF Taxonomic Backbone fallback (discussed separately) gets prioritized.
- Citation-line parsing (`sherborn/bibliography/extractor.py`) only
  successfully parsed title/year/authors for one of the five documents (the
  EJT-formatted Scarabaeidae catalogue). The other three journal formats
  returned `None` for all three fields, which silently disables the
  `original_description` document-role override for those documents. Not
  yet fixed.
- `data/md/scarabaeidae_docling.md` and
  `data/md/2677-Article_Text-11743-1-10-20241010_docling.md` are two
  conversions of the same underlying paper (same DOI, same claim output) —
  worth de-duplicating in `data/md/` at some point.

### Manual review pass on 12-Morales-3241 and Belostoma_zecai (2026-07-19)

Fixed against real output, all pushed:
- Synonymy-list citation fragments ("Champion, 1898: 150.") were being
  emitted as their own bogus `rank="species"` claims. Skipped when no
  genus is attached — already captured in `synonymy_text`.
- "Literatura citada" (and "Discusión"/"Agradecimientos") matched the
  bare-binomial regex and were misread as species. Added to the
  classifier's exclusion list and `_BLOCK_TERMINATOR_HEADINGS`.
- `parent_name` was blank whenever a document had no explicit
  "Genus X Author, Year" heading. Now falls back to the genus parsed
  from the binomial itself.
- Added `TaxonClaim.taxonomic_status`: a bare name found inside another
  species' synonymy block is now flagged `"synonym"` with `parent_name`
  pointing at the accepted name, instead of becoming an independent
  species claim.
- A synonymy list restating the heading's own name verbatim (e.g. citing
  when the current combination was first used) was producing a duplicate
  claim of the heading species. Now skipped.
- `export_taxon_claims.py` now also writes `<prefix>_venezuela_claims.csv`
  — the subset of claims with `mentions_venezuela=True` — alongside the
  full file, so a large monograph with mostly non-Venezuela records
  doesn't bury the few rows arthropoda.net actually needs.

Known, deliberately unfixed:
- `Belostoma_zecai` (a real "new species" paper) has no recoverable year
  anywhere in its extracted text — docling appears to drop the
  accepted/published date block during conversion for this journal. At
  the time, decided not to add a network DOI lookup just to backfill this
  one field (see below — superseded once BibTeX export needed the same
  lookup for a better-justified reason). `TaxonClaim.year` for this
  document's claims still isn't backfilled from it; would need explicitly
  wiring the fetched year back into `TaxonExtractor(document_year=...)`
  if wanted.

### Continued review pass: Canejoetal2026, scarabaeidae, and BibTeX export (2026-07-19)

- "New species"/"New records" (English organizational dividers within a
  Results section) hit the same bare-binomial-regex bug as "Literatura
  citada". Fixed the same way.
- `Tenagobia (Romanogobia) bolivariana` — this paper's *own* new species
  — was missing from claims entirely: none of the name regexes handled a
  parenthetical subgenus between genus and species, and `_NEW_SPECIES_RE`'s
  author group couldn't match multi-author citations ("Canejo & Moreira").
  Fixed both; also surfaced a second, previously-invisible synonym
  combination in the same document with the same subgenus shape.
- "## Type material" (distinct from the already-handled "type material
  examined") hit the same bare-binomial bug in the Scarabaeidae catalogue.
  Mapped into `_SECTION_KIND_MAP` as `material_examined` content.
- **Added BibTeX export** (`sherborn/exporters/bibtex.py`): one `.bib` per
  document via `fetch_bibtex_from_doi()` (previously written, unused —
  now wired in), with a `keywords` field listing every taxon extracted
  from the document. Decided this was different from the earlier
  "just fix one year" question — this is the actual taxon-to-bibliography
  link the Drupal import needs, so the network dependency is justified
  here even though the pipeline stays offline-first elsewhere. As a side
  effect, this DOI lookup does return the correct year for
  `Belostoma_zecai` (2024) — just not yet wired back into the claims CSV,
  see above.

### User-driven audit against the source PDF (2026-07-22)

Marco checked `2677-Article_Text-11743-1-10-20241010_venezuela_claims.csv`
directly against the original PDF and found real gaps -- the most
productive review pass yet, since it's ground truth rather than internal
consistency checking.

- **Stale `current_genus` leaking across genus sections**: a "II - Records
  to be confirmed for Venezuela" section lists species from multiple
  genera under one old genus heading with no per-genus subheadings; six
  `Canthidium` species were wrongly parented to a leftover `Anisocanthon`.
  Fixed by always preferring the genus parsed from each name's own
  binomial over the stale tracked one.
- **No awareness of the paper's own reliability tiers**: this catalogue
  splits species into "certainly present" (main list) / "II - Records to
  be confirmed for Venezuela" / "III - Erroneous records" (species the
  authors explicitly refute). `mentions_venezuela` had no concept of this
  and was counting refuted species as Venezuela-present. Added
  `TaxonClaim.venezuela_reliability`; `venezuela_claims.csv` now excludes
  only `"erroneous"`, keeping `"unconfirmed"` visible (flagged, not
  dropped) per Marco's explicit request.
- **Trailing figure references broke every name regex's end-anchor** (e.g.
  "Canthon bicolor Castelnau, 1840 Fig. 15A") — 25 headings in this
  document alone produced zero claims, not even low-confidence ones.
  Fixed with an optional trailing `Figs?\.` group.
- **docling's `<!-- formula-not-decoded -->` placeholder was silently
  discarding real heading text** — its markdown exporter drops
  `FormulaItem.orig` whenever formula enrichment is off (the default),
  and docling's layout model misclassified 28 italic species-name
  headings in this document as "formula" regions. Added a fallback
  export (`convert_new_pdfs.py:_export_markdown()`) that substitutes the
  real text back in; recovered all 14 real species Marco flagged as
  missing. `docling` was also never actually declared as a project
  dependency until now, despite being required by this script.

Net effect on `2677-Article_Text-11743-1-10-20241010` /
`scarabaeidae` (duplicate conversions of the same paper): 192 → 226
claims, 153 → 167 total Venezuela-flagged (142 confirmed + 25
unconfirmed, up from 128 confirmed before this pass), zero duplicates,
verified against all 5 documents with no regressions.

**Still open, not yet fixed:**
- **Trinomial (subspecies) names aren't supported at all** — no regex
  handles a third "Genus species subspecies" token. 11 of Marco's
  originally-reported 25 missing species are subspecies (e.g.
  `Canthon septemmaculatus linearis`, `Phanaeus prasinus joliyi`). Real
  feature work: needs `TaxonClaim` to support a subspecies rank, not
  just a regex extension.
- The paper's own stated count ("149 species certainly present") vs. the
  pipeline's confirmed count (142, now much closer than the session's
  starting point of 136 total/undifferentiated) hasn't been fully
  reconciled name-by-name. Worth a closer pass before treating either
  number as ground truth for validation purposes.

**Two ideas from Marco for next session, not started:**
- ~~**Reverse Venezuela-mention audit.**~~ Built 2026-07-24, see below.
- **Locality gazetteer for implicit Venezuela mentions.** Older literature
  often doesn't say "Venezuela" explicitly, only a Venezuelan state
  (Aragua, Carabobo, Bolívar, Mérida, Táchira, Zulia, etc.) or a
  historical collection site ("La Guayra"/La Guaira, Angostura for
  Ciudad Bolívar). A locality gazetteer, structurally parallel to
  `sherborn/taxonomy/gazetteer.py`, could catch these. Caveat: several of
  these names are ambiguous outside Venezuela — "Bolívar" is also a
  Colombian state and a common species-epithet eponym (`bolivariense`/
  `bolivariensis`, seen directly in this session's corpus); "Mérida"
  exists in Spain and Mexico too. A locality-gazetteer hit should be a
  separate, lower-confidence signal (e.g. `possible_venezuela_locality`)
  flagged for review, not auto-promoted to `mentions_venezuela=True` the
  way the literal country name is. The state-level list is small and
  well-defined and worth doing first; historical/alternate place names
  are open-ended and will never have complete coverage.

### Reverse Venezuela-mention audit, and a real bug it found (2026-07-24)

Built `scripts/venezuela_mention_audit.py`: for every document node whose
text contains the literal word "Venezuela", walks backward through the
document to the nearest node that classifies as a genus/species name
(reusing `TaxonHeadingClassifier`), independent of the pipeline's own
forward section-aware parse. Flags any such taxon with no matching claim
at all, or with a claim not counted as a Venezuela mention. Run against
all 5 documents in `data/md/`.

**Confirmed and fixed:** the `## Literature record(s)` section (citations
of *other* papers reporting a species from a locality — the primary
evidence for "records to be confirmed" / "erroneous records" tiered
catalogues, where the species wasn't examined firsthand in this
document) was captured into `_apply_venezuela_flags`'s internal
`section_texts` but never actually checked for "venezuela", unlike
`material_examined`/`distribution`. Added `TaxonClaim.literature_text` /
`literature_venezuela`, checked the same way as the other three signals,
and included in both the extractor's own `any_venezuela` role-tagging
check and `export_taxon_claims.py`'s `_mentions_venezuela`. Verified on
`2677-Article_Text-11743-1-10-20241010`/`scarabaeidae` (duplicate
conversions of the same paper): Venezuela-flagged claims 167 → 175 (8
"unconfirmed"-tier species recovered, e.g. `Canthon quadriguttatus`,
`Scatimus ovatus`), total claim count unchanged at 226 (no new/duplicate
claims, just corrected flags on existing ones), all 5 documents still
process cleanly.

**Two more bugs the audit surfaced in `12-Morales-3241`** (Marco chose to
fix only the literature-record gap in the first pass; came back for the
other two the same day):

- **Docling ligature corruption breaks a heading regex — fixed
  2026-07-25.** Docling renders "flavolineatus" as `"fl  avolineatus"`
  (extra spaces from a broken ligature) — same bug family as the
  `formula-not-decoded` fix from 2026-07-22, a different document/
  mechanism. Broke `_SPECIES_RE` (no internal whitespace allowed in a
  species epithet), so `Eurygerris flavolineatus` got zero claims, AND
  the block-scan for the *previous* species (`fuscinervis`) ran straight
  through into `flavolineatus`'s own Material Examined/Distribution
  content, corrupting `fuscinervis`'s claim too. Fixed with
  `_LIGATURE_SPLIT_RE`: rejoins `"fi"`/`"fl"` followed by 2+ spaces and a
  lowercase letter, applied at the top of
  `TaxonHeadingClassifier.classify()` before whitespace collapsing (which
  runs after and would otherwise leave exactly one space — still enough
  to break the regex). Only `"fi"`/`"fl"` confirmed so far; the other
  standard Latin ligatures (`ffi`, `ffl`, `ff`) may need adding later if
  seen. 56 ligature-split words total in this document but only 1 landed
  in a heading; other documents in the corpus showed 0.
- **Inline section-label matching breaks on docling's doubled internal
  spaces — fixed 2026-07-25, found while verifying the ligature fix
  above.** Turned out to be the bigger issue of the two, and not
  isolated to one document. `_INLINE_SECTION_RE` (recognizes run-in
  labels like `"Material examinado. Holotipo..."`) was matched against
  the *uncollapsed* text, while the rest of the module already collapses
  whitespace before comparing. Docling regularly inserts a doubled space
  inside multi-word labels (`"Material  examinado"`, `"Distribución  y
  microhábitats"`) — every one of these silently failed to match, so the
  real content fell through to whatever section was already active
  (usually `synonymy`) instead of switching to `material_examined`/
  `distribution`. This is what made `fuscinervis`'s own real Venezuela
  evidence ("VENEZUELA. MERIDA: ...") invisible even after the ligature
  fix above landed. Doubled-internal-space patterns appear 114–376 times
  per document across *all 5* documents in the corpus, not just this
  one. Fixed by collapsing whitespace once in `_apply_venezuela_flags`
  and `_is_section_boundary` and reusing that collapsed text for both the
  exact-label check and the inline-regex match, instead of recomputing
  (and getting different answers) in two places.

  Net effect on `12-Morales-3241`: 8 → 9 claims (`flavolineatus`
  recovered), 5 → 6 Venezuela-flagged, audit flags 3 → 0. No change to
  claim counts on the other 4 documents (these two bugs didn't happen to
  manifest there), confirming no regressions.

- **Multi-citation paragraphs break the full-line `$` anchor — fixed
  2026-07-25.** When docling glues a species name and its immediate synonymy citation into
  one paragraph with no line break (instead of separate lines/paragraphs,
  which is the more common case and works fine), the trailing text breaks
  every name regex's end-anchor and the whole paragraph is classified
  `NOT_A_TAXON` — same failure mode as the already-fixed trailing-"Fig."
  case, but for arbitrary trailing content instead of just figure
  references. Made `Eurygerris beieri`, `Eurygerris atrekes` and
  `Tachygerris dentiferus` entirely invisible (zero claims), with
  `atrekes`'s content bleeding into the neighboring `summatis` claim.

  Fixed with `_SPECIES_WITH_TRAILING_TEXT_RE`, an unanchored fallback
  tried only after the strict full-line `_SPECIES_RE` fails. **The regex
  alone is nowhere near safe** — a normal synonymy-list opening line
  ("Anomiopus alexandrei Canhedo, 2006: 434 (original description). Type
  locality: ...") has exactly the same prefix shape, and a first attempt
  matched 110 of them in `2677-Article_Text` alone: 226 → 340 claims and
  Venezuela-flagged *dropped* 175 → 79, since each bogus claim also
  truncated the preceding species' block scan. What makes it safe are two
  post-match checks in `classify()`:
  1. A fresh capitalized word must follow immediately — the actual
     signature of a docling-glued block boundary (the next citation
     starts with its own genus name). Ordinary synonymy lines continue
     with a page locator or lowercase text (": 40 (original
     description).") and are rejected. This does essentially all the
     discriminating work on the current corpus.
  2. The species epithet must reappear later in the text — a synonymy
     list re-cites the same species under each subsequent combination.
     Redundant with (1) on every document seen so far, but guards the
     "Genus species Author, Year Type locality: Brazil..." shape, which
     is everywhere in this corpus and which (1) alone would accept.

  Also required a `{3,}` floor on the species epithet: without it the
  two-author citation "Drake y Harris, 1934: 201." parses as
  genus="Drake", species="y" (Spanish "and"), author="Harris".

  Net effect on `12-Morales-3241`: 9 → 12 claims, all 11 real species now
  present with no duplicates. All four other documents returned to their
  exact pre-fix baselines (226/175, 27/9, 6/1), confirming the guards
  hold. The one new audit flag in `12-Morales-3241` is a benign false
  positive: genus-level distribution text for *Eurygerris* attributed to
  the nearest preceding species, because the bare genus heading
  "Eurygerris Hungerford y Matsuda, 1958b" isn't recognized at all —
  `_GENUS_RE` requires a literal leading "Genus" keyword. Worth fixing
  separately; the audit surfaced it, which is the audit doing its job.

### Corpus widened to 10 documents (2026-07-25)

With the known bugs in the original 5 documents cleared, Marco converted 5
more PDFs to test genuinely new structures rather than re-surface fixed
ones. All five original documents came through at their exact prior
baselines, confirming the day's fixes hold on new material. The new
documents immediately exposed three more structural gaps, all now fixed:

- **`_NEW_SPECIES_RE` author group stopped at the first comma.** It was
  `[^,]*?`, built for "Canejo & Moreira"; a three-author list with
  internal commas ("Theritas silma Martins, Faynel, & Robbins, new
  species") failed to match, and `2016-MartinsFaynelRobbins` produced
  **zero claims**. Now allows commas inside the group.
- **`_NEW_SPECIES_RE` required an author at all.** "Propetes sakakibara
  sp. nov." has none. The author group is now optional — the "sp.
  nov."/"new species" marker is what identifies the pattern.
- **Bare suprageneric headings were invisible.** `_GENUS_RE` requires a
  literal leading "Genus" keyword, but the far more common convention is
  just "Propetes Walker, 1851" / "Antiteuchus Dallas, 1851". Added
  `_BARE_SUPRASPECIFIC_RE`.

  This one is only safe because it is **restricted to Heading nodes**.
  The pattern matches 72 times across the 10-document corpus, but ~65 of
  those are reference-list entries ("Harold E. 1868a. Monographie der
  gattung Canthon . Berliner ...") which share the identical "Word
  Author, Year" prefix — and references are always Paragraph nodes,
  never Headings. Do not relax that restriction without re-running the
  count.

  Suprageneric names are structurally indistinguishable from genera
  ("Coreinae Leach, 1815" is a subfamily, "Acanthocephalini Stål, 1870"
  a tribe), so rank is inferred from the ICZN family-group suffix
  (`_RANK_BY_SUFFIX`: -oidea/-idae/-inae/-ini, else genus) rather than
  recording every one as a genus. `TaxonClaim.rank` is free-form, so no
  schema change was needed, but **downstream consumers now have to
  expect ranks other than genus/species** — the Drupal export path in
  particular. A tribe/subfamily is also explicitly barred from becoming
  `current_genus`, so it can never be recorded as some species' parent
  genus.

Claim counts, new documents (before → after): `1137_Leavengood` 4 → 7,
`2016-Martins` 0 → 1, `Coccoderus` 4 → 5, `Prando` 2 → 4,
`cPcNLPnxTj3SNpMvfLBSvWb` 16 → 24. All five original documents
unchanged.

**Still open, found in this pass:**
- **Abbreviated genus names aren't resolved.** `2016-Martins` still
  yields only 1 claim from a 47 KB paper because it refers to its
  species as "T. lisus", "T. viresco", "T. espiritosanto" throughout
  after the first mention — standard taxonomic style. Resolving "T." back
  to "Theritas" from the surrounding context would recover most of that
  document, and this convention is near-universal in the literature, so
  it likely affects every document in the corpus to some degree.

### User-driven audit against the source PDFs, round 2 (2026-07-26)

Marco re-ran full-corpus extraction after the 10-document widening and checked
every `_venezuela_claims.csv` against its source PDF -- same review method as
2026-07-22, applied to the wider corpus. Found four bugs, all fixed:

- **`_NEW_SPECIES_RE` compiled with a global `re.IGNORECASE`.** The flag also
  made every `[A-Z]` character class in the pattern match lowercase letters,
  silently deleting the "must start with a capital letter" safeguard those
  classes exist to enforce. A docling-glued dichotomous-key fragment that
  begins mid-sentence in lowercase ("ausente ou reduzido a uma pequena
  convexidade... A. beckerae sp. nov.") matched in full in
  `cPcNLPnxTj3SNpMvfLBSvWb_docling.md` -- "ausente"/"ou" read as genus/
  species, confidence 1.0, not even flagged for review. Fixed by scoping the
  case-insensitivity to just the "new species"/"sp. nov." marker via a scoped
  `(?i:...)` group instead of a global flag.
- **Bare two-word "Capitalized lowercase" headings with no author/year are
  read as an INCOMPLETE species fragment**, on the assumption (correct
  elsewhere in the corpus) that this shape is the other half of a species
  heading split by a page break. `A_revised_morphology-based_phylogeny_of_
  Coccoderus_docling.md` is a cladistics paper with morphological
  section headings shaped the same way -- "Key words", "Male terminalia",
  "Female terminalia" -- each became a bogus claim. Restricting the bare-
  binomial case to headings only was tried and rejected: ~80 real species
  names in `2677-Article_Text`/`scarabaeidae` checklists are cited with no
  author/year at all and are NOT headings, so that would have deleted
  correct data. Fixed narrowly instead by adding the three specific labels
  to `KNOWN_SECTION_LABELS`. Side effect: the bogus "Key words" heading had
  been wrongly opening a synonymy zone, which caused the paper's own new
  species `Coccoderus trimaculatus sp. nov.` to be misclassified as a
  *synonym of "Key words"* instead of its own species with no Material
  Examined/Distribution data of its own. Now correctly a top-level species
  with `original_description` role and full evidence text.
- **`_SPECIES_RE`'s plain (non-parenthetical) author group is an unbounded
  lazy `.+?`, anchored only by "ends in 4 digits then end-of-string".**
  For a Paragraph/BulletList (unlike a short heading line), "end-of-string"
  can be hundreds of characters away. A bibliography paragraph in
  `2677-Article_Text`/`scarabaeidae` -- "Montes de Oca E. & Halffter G.
  1995. Daily and seasonal activities... https://doi.org/10.1080/
  03946975.1995.10539277" -- matched in full: genus="Montes", species="de",
  and the entire ~250-character rest of the citation (including its own
  embedded sentence periods) captured as "authorship", with the DOI's own
  trailing digits read as the year. Confidence 1.0. Scanned every genuine
  non-heading author match in the corpus and found none contain a period
  (real ones are bare surname lists: "Nunes & Vaz-de-Mello", "Martínez &amp;
  Martínez") -- fixed by rejecting any plain-author match whose captured
  text contains ".". Re-run this scan before relaxing the guard.
- **A species account's own opening line was assumed to always be a
  Heading**, and only a Heading was allowed to (re)open a synonymy zone for
  the bare names that follow it. `cPcNLPnxTj3SNpMvfLBSvWb_docling.md` has
  "Antiteuchus mixtus (Fabricius, 1787)" and "Antiteuchus macraspis (Perty,
  1834)" as plain Paragraphs -- docling dropped their "##" markup, while
  most other species accounts in the same document got one. Since the zone
  never opened, their real junior synonyms just after them ("Dinocoris
  macraspis", "Mecistorhinus (Mecistorhinus) unicolor") fell outside any
  zone and became bogus independent species claims instead of synonyms of
  the right accepted name. Fixed by dropping the Heading restriction and
  keying off `claim.rank == "species" and not is_synonym` instead --
  already implies the whole node text matched a name regex with nothing
  else on the line, indistinguishable from a heading in practice. First
  attempt over-corrected: reopening the zone for a synonym citation that
  itself parses as SPECIES-kind (has its own author/year, e.g. "Ontherus
  mirandai Pereira, 1954b: 461 (original description)...") caused the
  *next* real name to be misread as a synonym of that synonym -- caught by
  re-diffing the full corpus before considering the fix done; `and not
  is_synonym` closed the hole. Confirmed generalizing correctly beyond the
  Antiteuchus paper: also fixed `Belostoma foveolatum`→`Zaitha foveolata`,
  `Halobatopsis platensis`→`Trepobates platensis`, `Appasus quadrivittatus`
  →`Sphaerodema quadrivittatus`, and `Ontherus lichyi`/`Ontherus mirandai`
  in `2677-Article_Text`/`scarabaeidae` (this last one only after the
  `is_synonym` correction).

Net effect: 538 → 532 total claims across the 10-document combined review
export (6 bogus entries removed), zero unintended line-count changes
anywhere else in the corpus after the `is_synonym` correction, confirmed by
diffing all ten documents' full claim sets field-by-field.

### Antiteuchus false-Venezuela-flag correction, round 3 (2026-07-26, same day)

Round 2 above closed by telling Marco the `A. exiguus`/`A. costaricensis`
Venezuela flags were "correctly parsed, not a bug -- if wrong, it's a
disagreement with the source paper." That was wrong, and Marco caught it by
photographing both species' actual Material Examined sections from the PDF:
`A. exiguus`'s real holotype/paratypes are all Brazil, Amazonas (Rio Urucu,
Juruá, Coari); `A. costaricensis`'s real distribution is Costa Rica and
Panama only. Neither mentions Venezuela anywhere. The lesson: "the extracted
text matches literal words in the PDF" is not the same check as "the
extracted text is actually this species' own text" -- the claim's evidence
came from the right document but the wrong species' section, and no amount
of re-reading the extracted text alone would have caught that; it took the
source PDF.

Root cause: at least 13 species headings in this one document have a
trailing figure reference wrapped in its own parentheses, e.g. "Antiteuchus rufitarsus
(Figs. 55-61, 302)" (no author/year -- its citation is a separate paragraph
right after) or "Antiteuchus bartletti Ruckes, 1964 (Figs. 112-118, 304)"
(a normal citation, PLUS a second trailing parenthetical). No regex here
handled either shape, so these headings classified as `NOT_A_TAXON` --
invisible both as their own claim AND, more damagingly, as a stop condition
for `_apply_venezuela_flags`'s forward block-scan of the PRECEDING species.
`A. exiguus`'s scan ran straight through the entirety of `A. rufitarsus`'s
own heading, redescription, and holotype record (including ITS real
"VENEZUELA, Amazonas: Cerro da Neblina" locality) before finally stopping
several species later. `A. costaricensis` similarly absorbed part of `A.
melanoleucus`'s real "VENEZUELA, Tachira: Rio Frio" distribution.

Fixed in two parts:
1. Extended `_TRAILING_FIGURE_RE` with a second alternative for the
   parenthesized `(Figs. N[-M][, N2...])` shape, on top of the existing
   bare (unparenthesized) form.
2. `_apply_venezuela_flags`'s block-scan only stopped at a `GENUS`/`SPECIES`
   result; extended to also stop at an `INCOMPLETE` result with a genus
   parsed (a species heading citing no inline author/year is still a new
   taxon starting). **Restricted to Heading nodes** -- first attempt
   without that restriction caused a real regression: a docling italics-
   splitting artifact renders "*Ontherus mirandai* - Pereira & Martínez
   1960: 49 (cited as synonym of *Ontherus lichyi*)." as three separate
   Paragraph/BulletList fragments, and the bare "Ontherus mirandai"
   fragment is `INCOMPLETE`-with-genus but is NOT a new species -- it's
   restating a name from within `Ontherus lichyi`'s own synonymy list. Without
   the Heading restriction, this incorrectly truncated `Ontherus lichyi`'s
   own block-scan several nodes early, deleting its genuine Material
   Examined data. Caught by re-diffing the full corpus before considering
   the fix done, same discipline as the `is_synonym` fix earlier this day.

Net effect on `cPcNLPnxTj3SNpMvfLBSvWb`: 24 → 47 claims (22 previously-
invisible species recovered: `pictus`, `guianensis`, `amplus`, `supinatus`,
`fulvescens`, `confinium`, `nigricans`, `sepulcralis`, `innocens`,
`rolstoni`, `nebulosus`, `pallescens`, `rideri`, `radians`, `tripterus`,
`graziae`, `rufitarsus`, `ruckesi`, `geometricus`, `peruensis`, `mimeticus`,
`bartletti`), `A. exiguus`/`A. costaricensis` correctly dropped from
Venezuela-flagged claims, `A. rufitarsus`/`A. melanoleucus` correctly added
(both genuinely Venezuela-occurring per their own now-correctly-scoped
text). Also recovered 2 more previously-invisible species elsewhere in the
corpus (`Tenagobia socialis`, `Australambrysus margaritifer` in
`Canejoetal2026AnewspeciesofTenagobia`, same trailing-figure-reference
shape). Confirmed zero changes to any other document's claim set after the
Heading restriction. Combined review export: 532 → 557 total claims.

**Found, not fixed -- needs a new capability, not a regex tweak:** Marco
flagged four missing Coccoderus species (`bisignatus`, `spinulicornis`,
`longespinicornis`, `sexguttatus`) in
`A_revised_morphology-based_phylogeny_of_Coccoderus`. Root cause: they exist
only inside two Markdown Table nodes -- a clean "Table 1. List of species of
Coccoderus" manifest, and a badly garbled two-column identification key that
docling flattened to one column, scrambling reading order for roughly half
its rows. `TaxonExtractor.extract()` doesn't process `Table` nodes at all
right now (they fall into an `else: continue` alongside Figures). All four
target rows are among the intact ones in the key (clean trailing "...
VENEZUELA, ... Coccoderus bisignatus Buquet, 1840" shape) and appear
verbatim in Table 1 too. Tables also appear in half the corpus for
non-key purposes (institution-abbreviation glossaries, distance matrices,
summary counts) that must not start producing claims. This needs: Table-row
support in the extractor, a new trailing-citation regex (search from the
row's end rather than match from its start -- the opposite anchoring from
every existing regex here), and a way to capture the country list that
precedes the citation in the SAME row as that claim's own distribution text,
since there's no separate forward-scanned section to find it in. Scoped as
real feature work, not started this session -- deferred pending Marco's
priority call.

### Found, not fixed -- species mentioned only in narrative prose, no heading of their own (2026-07-30)

Marco flagged that `Belostoma_zecai_claims.csv` was missing two species
genuinely occurring in Venezuela: *Belostoma fittkaui* and *B. sayagoi*,
noted in the Discussion/Introduction as "distributed only in the Amazon
region of Brazil, Colombia and Venezuela" and "collected from Amazonian
streams or rivers in Brazil, Colombia, and Venezuela." Confirmed directly
against `data/md/Belostoma_zecai_docling.md` -- neither species has its
own heading anywhere in this document (their own descriptions are in a
separate 2021 paper; this one only compares against them), so
`TaxonExtractor.extract()` never produces a claim for either one at all --
not in `_claims.csv`, `_venezuela_claims.csv`, `.bib` keywords, or either
Drupal export. This is a different failure mode than the `mentions_venezuela`
filter bug fixed the same day (above): that bug hid claims that already
existed; this one is a claim that's never created in the first place,
since the extractor only ever matches species names anchored at the start
of a Heading/Paragraph node (a name occupying the whole line), not a name
mentioned as a substring inside a longer narrative sentence.

(For contrast, *Belostoma amazonum* in the same document -- which does
have its own heading -- was extracted correctly with `mentions_venezuela=
True`; it's absent from the new-taxon-proposal file only because
`gazetteer_status=known`, i.e. it's already a term on arthropoda.net. That
part is working as designed, not a bug.)

Scoped as real feature work, not started: would need scanning
paragraph/discussion-level text for known taxon-name substrings near a
geographic mention, which is a different extraction strategy than the
current heading-anchored one, plus a real attribution-risk question (a
sentence naming multiple species and multiple countries together, e.g.
"Brazil, Colombia, and Venezuela" for two species in one clause, needs a
policy on whether/how to attribute the country list to each name rather
than assuming all-to-all) -- exactly the kind of misattribution the
Antiteuchus block-scan bugs earlier this project already burned time on.
Deferred pending Marco's priority call; do not attempt without re-diffing
the full corpus afterward per established practice.

## Libro Azul re-OCR and monograph heading fixes (2026-11-27)

- The 1997 Bechyne volumes carried an old Acrobat "Paper Capture" text layer
  that garbled names ("Diabrctica baheala" for "Diabrotica balteata").
  Re-converted with Apple Vision (`convert_new_pdfs.py --vision --overwrite`,
  macOS only, about 7 minutes for both).
- Extractor: "n. sp." lines on Paragraph nodes are no longer filed as
  synonyms; "(nov. comb.)", "s. lat.", yearless "(Author)", nominate and
  context-supported trinomials, and footnote-marked headings now produce
  claims; "Sociedad ... 1997-1999" is no longer a genus.
- Re-diffed all 30 documents (28 archived + 2). Archived documents gained
  many previously invisible headings, mostly in 1970_Separata_182.
- Claims, old text and extractor -> new: Parte I 167 -> 279, Parte II
  43 -> 109. Not all verified against the pages.

**Still open:**
- Accounts whose locality text lacks the word "VENEZUELA" are missed:
  *Neobrotica flavipes* (omitted in print) and *Cyrsylus santoensis* (word
  garbled by OCR). Supports the locality gazetteer idea.
- *Maecolaspis lebasiformis* is still filed as a synonym (bare name after a
  footnote).

**Fixed after review:**
- 1985_Separata_198 (Aphthonini): pen crosses after "n. sp."/"(n. comb.)",
  nominate subspecies marked "n. sp.", trinomial combinations on Paragraph
  nodes, and closing country ranges ("Colombia - Venezuela.") are now read.
  *Lupraea biferestrata* (figure caption) and *L. fulviocollis* are misprints,
  now in the corrections file. The "Venezuela." line under *Brasilaphthona
  lineolata* (p. 163) was lost in conversion and restored by hand in the
  Markdown; reconverting with `--overwrite` would drop it again.
- Marco's rule: a species inherits a Venezuela record from any of its
  subspecies in the same document (not from synonyms or refuted records).
  The claim lists them in `subspecies_venezuela`; its own evidence flags stay
  untouched.
- *Allocolapis* and *Gynandrobotica* are misprints in the book itself. Genus
  corrections now live in `data/taxonomy/name_corrections.csv`; evidence text
  keeps the printed spelling.
- *Dircema nigripenne* (book) is *D. nigripennis* (reference list), confirmed
  by Marco; the corrections file also takes binomials.
- The gazetteer never loaded subspecies, so all of them were exported as new
  (36 of 83 proposed terms were duplicates). It now does; a subspecies is a
  possible match only when its final epithet differs by at most one letter.
  Drupal taxonomy export: 38 rows, none an exact name already on file.
  Earlier subspecies imports into arthropoda.net should be checked.

## Exporters moved to the Chrysomelidae feed model (2026-11-28)

The arthropoda.net data model is obsolete as an export target; both sites will
run the chrysomelidae-drupal code. This supersedes the exporter formats
described under Phase 1 above (Zotero CSV, Manual Tags, taxonomy terms).

- All four exporters write the columns of the feed types in
  chrysomelidae-drupal's `config/sync`.
- They export only what the target site lacks, read from a snapshot
  (`scripts/pull_site_snapshot.py` -> `data/site/`). Site records may have
  been corrected by hand, so they are linked to, never re-sent.
- Identifiers are deterministic. Checklist GUIDs are kept; per-document
  reference keys are pinned in `data/metadata/document_references.csv`.
- Names that look like another spelling of a site or checklist name are held
  in a `*_held.csv` for the curator instead of being exported.
- Not yet verified by a real import. `sherborn/taxonomy/ancestry.py` is now
  used only by its own test.

## Extractor fixes from 1977_Separata_193 (2026-11-29)

German paper, mixed-case "Venezuela, State: ..." locality lists, headings
split or unread by docling. Venezuela-flagged claims for it: 3 -> 35, and the
one wrong attribution (*Alagoasa cribriceps* given the next account's record)
is gone.

- Reads: authored or marked trinomial headings, "Gen."/"Género" banners,
  headings split from their author or "n. sp.", abbreviated-genus new
  subspecies, "*Name" headings, the state-level locality list.
- Ends an account at: key couplets and dot leaders, unreadable new-taxon or
  "(n. comb.)" lines, "N. GEN. X" and "sp. geogr." headings, bare trinomial
  lines. Literature citations are not locality lists.
- Re-diffed all 31 documents. Most changes elsewhere remove text that
  belonged to another taxon, chiefly in the Libro Azul volumes. Additions
  were spot-checked, not all verified against pages.
- Five country records already on the Chrysomelidae site come from that
  contamination and need removing by hand: *Disonycha glabrata* (Brasil),
  *Omophoita aequatorialis variabilis* (Bolivia, Colombia), *Exora olivacea*
  (Colombia), *Hecataeus nirguus* (Panama). *Dircema nigripennis
  rortundicolle* (Venezuela) in the old combined feed is also wrong.

**Still open:**
- Species that appear only inside identification keys get no claim, so their
  localities are dropped (*Walterianella*, *Capraita* keys in 193).
- *Strabala scutellaris* (193): "in Venezuela weit verbreitet:" is not read.
- Unclaimed accounts: *Syphraea speciosa petulans* (1978_Separata_194_0/195),
  *Brasilaphthona cryptomorpha aurulenta* (1985, Libro Azul).
- Country lists in German ("Brasilien", "Kolumbien") are not read.

## All recorded countries in the geography feed (2026-11-29)

Curator's rule: Venezuela stays the target, but each taxon needs its wider
distribution, above all when it is called endemic.

- Claims carry `countries`: distribution text, type locality, and locality
  lists in the account (not prose, citations or collection addresses).
  German, French and old Guiana spellings are recognized.
- The feed now reads `*_claims.csv`: one row per country for every taxon
  recorded from Venezuela or already on the site. Species inherit their
  subspecies' countries.
- A Venezuela row is `endemic` only if the paper or the checklist `endemic`
  column says so and no other country is known; otherwise the row is flagged
  "CHECK". None of the four rebuilt documents' taxa has a checklist label.
- Existing site records are never re-sent, so their status stays `native`.

**Still open:** a taxon whose only Venezuela mention is a country list is not
yet Venezuela-flagged, so the taxa feed does not offer it; its geography row
is marked "CHECK". Brazilian states are not exported as regions.

## Phase 2 — Additional document sources

Deferred until Phase 1 runs reliably end-to-end. All sources are meant to
feed the same `Document` builder pipeline via a common provider interface
(`search`, `get_metadata`, `download_pdf`, `download_ocr`, `download_images`),
so the extraction logic stays source-agnostic.

- **Biodiversity Heritage Library (BHL)** — the source with the clearest
  payoff. BHL exposes structured metadata, OCR text, page images, and stable
  IDs via API, not just raw PDFs. Discussed uses: bulk-harvesting pre-1950
  Venezuelan literature, searching by scientific name across millions of
  pages for historical distribution records, ingesting entire bibliographies
  of known historical taxonomists (Bequaert, Brèthes, Roewer, Petrunkevitch,
  Caporiacco), and using BHL purely as a bibliographic gap detector against
  the existing library. Raised as a strong Phase 2 candidate — not started.
- Archive.org, Google/Google Scholar, Crossref, Zenodo, GBIF Literature —
  named as future providers in the same pattern; no design work done.

## Phase 3 — Handwriting digitization (idea, not designed)

A specific, concrete opportunity: a taxonomist's extensive handwritten notes
and complete inventory of Chrysomelidae beetles from the MIZA collection —
likely containing determinations, synonymies, locality records, and
unpublished taxonomic opinions that exist nowhere else. Discussed as a
per-taxonomist handwriting recognition model (consistent handwriting style
makes this tractable) feeding a structured parser, cross-checked against the
taxonomy backbone/collector database/locality gazetteer, ultimately linked
into the same evidence-traceable knowledge graph as literature-derived
claims. Purely conversational at this point — no code, no chosen tooling.

## Phase 4 — Discovery module (idea, not designed)

Turning Sherborn from an extractor into a proactive research assistant:
answering questions like "what new Venezuelan Coleoptera papers appeared this
month?" or "do I already have every publication by Bequaert?" Depends on
Phase 1 (a real bibliography to query against) and likely Phase 2 (BHL as a
discovery source). Not designed.

## Working principle

Resist starting Phase 2+ work while Phase 1 has open items. This isn't
arbitrary process — it's a direct response to why this project moved off
ChatGPT: building breadth (exporters, LLM layer, new sources) before the core
model (Document -> Claims -> Evidence) was solid produced repeated
"constant changes of direction" with no working end-to-end pipeline to show
for it.
