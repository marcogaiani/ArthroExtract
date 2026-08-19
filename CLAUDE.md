# Sherborn (ArthroExtract)

AI-assisted platform for extracting structured, evidence-based taxonomic
knowledge from scientific literature — named after Charles Davies Sherborn,
compiler of the *Index Animalium*. Python package is still named `sherborn`;
the GitHub remote is still named `ArthroExtract` (renamed at the project
level, not yet renamed everywhere).

**Core philosophy:** extractors never produce facts directly — they produce
**Claims** (typed, confidence-scored, evidence-backed hypotheses) that only
become validated knowledge after review, always traceable back to the exact
source document/node:

```
Document -> Parser -> Extractors -> Claims -> Validation -> Knowledge
```

Read this file first in a new session, then go straight to
[`docs/00-vision.md`](docs/00-vision.md) (philosophy, ~1 page) and
[`docs/roadmap.md`](docs/roadmap.md) (what's actually built vs. decided vs.
just an idea — actively maintained session-by-session). Those two files are
the authoritative source for project state; prefer them over this file or
memory, which both lag the repo.

## Ecosystem map

| Repo | Role | Status |
|---|---|---|
| **`~/Projects/ArthroExtract`** (this repo, package `sherborn`) | Literature extraction pipeline: PDF → Document → Claims → exporters | Active, Phase 1 (core pipeline) in progress |
| `~/Projects/chrysomelidae-drupal` | Drupal 11 site (`arthropoda.net` dev copy) — the destination for this pipeline's exporters (bibliography, taxonomy, references, geography) | Active |
| `~/Projects/Chrysomelidae` | React tree widget on the Drupal site — does not consume this pipeline's output directly | Active |
| `~/Sites/arthropoda-docker`, `~/Sites/arthropoda.info` | Legacy Drupal 7 site | **Abandoned — ignore**, except as the source schema for a future D7→D11 migration |

**Cross-repo join key:** every exported row carries a `guid` so the Drupal
side (and a future D7 migration) can match records without duplicating them
on re-import — see `sherborn/taxonomy/ancestry.py` and the exporters in
`sherborn/exporters/` for how it's threaded through.

## Dev quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
pytest                              # sherborn/tests/, tests/
python scripts/convert_with_docling.py   # PDF -> data/md/*.md
python scripts/export_taxon_claims.py    # run the extraction pipeline -> CSV
```

Drupal-facing exporters (all in `scripts/`, backed by `sherborn/exporters/`):
`export_drupal_bibliography.py`, `export_drupal_taxonomy.py`,
`export_taxon_references.py`, `export_taxon_geography.py`. Most recently
touched to match arthropoda.net's *real* Drupal import feed format, not a
guessed one — see the "reference-schema-sourcing technique" below before
building the next one.

## Working principles

- **Core before breadth — this is *why the project exists in this form*.**
  Marco moved off ChatGPT specifically because building breadth (exporters,
  LLM layer, new sources) before the core `Document -> Claims -> Evidence`
  model was solid produced repeated "constant changes of direction" with
  nothing working end-to-end to show for it. Default response to any new
  module/data-source proposal (BHL provider, MIZA handwriting OCR, an LLM
  extraction layer) is: check `docs/roadmap.md`'s Phase 1 checklist first —
  if it has open items, that's what's next, not the new idea. Roadmap
  phases and their scoping are detailed further in memory
  (`sherborn_project_vision`, `sherborn_scope_discipline`,
  `sherborn_bhl_provider`, `sherborn_miza_notebooks`) but `docs/roadmap.md`
  is the up-to-date source.
- **Verification means tracing evidence to the right taxon, not just
  matching text.** A claim's cited text being genuinely present in the
  source PDF is not proof it's correctly attributed — docling's
  inconsistent heading detection has repeatedly let one species' block-scan
  run past an unrecognized heading and absorb a neighboring species' real
  data (the recurring `Antiteuchus`-style bug: `A. exiguus` was flagged
  correct because its Venezuela text existed in the PDF, but that text
  actually belonged to `A. rufitarsus`, a different, adjacent species).
  Before telling Marco a flagged claim is correct, check whose heading
  precedes the cited text, not just whether the words exist in the
  document.
- **Always re-diff the full corpus before considering an extraction fix
  done.** Several fixes in this repo's history (the trailing-figure-
  reference regex, the block-scan stop-condition change) initially looked
  correct in isolation but caused real regressions elsewhere in the corpus,
  caught only by re-running the full pipeline and diffing every document's
  claim set, not just the one that motivated the fix.
- **Ask for a real export/endpoint sample before guessing a schema.** The
  bibliography exporter matches arthropoda.net's Drupal import format
  exactly because Marco supplied a real Zotero CSV export as ground truth,
  not because field names were guessed. Do the same for any new
  Drupal-facing exporter.

## Current state (see `docs/roadmap.md` for the live version)

Phase 1 core pipeline is mostly built and running end-to-end on real
Venezuelan arthropod literature: PDF→Markdown (docling), Document
model/lexer/builder, Claims model, taxon extractor, taxonomy gazetteer
(~21,700-row reference CSV), bibliography extraction, BibTeX export, and
four Drupal-facing exporters (bibliography, taxonomy, references,
geography) — most recently aligned to match the real Drupal import feed
format. Still open in Phase 1: a real validation/review workflow, the LLM
extraction layer (`sherborn/llm/` is an empty stub), table-row extraction
(species that appear only inside Markdown tables aren't picked up yet), and
narrative-mention extraction (species named only in running prose, not
their own heading, are currently invisible to the extractor). Phase 2 (BHL
and other providers) and Phase 3 (MIZA handwriting digitization) are
scoped but not started.
