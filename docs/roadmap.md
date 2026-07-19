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
- [ ] Exporters (`sherborn/exporters/`) — currently an empty stub; the Drupal
      export path (the actual end goal) doesn't exist yet
- [ ] Test coverage for the extractor/gazetteer/bibliography modules — tests
      currently only cover the Markdown parser and Document model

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
