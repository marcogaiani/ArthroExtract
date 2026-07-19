# Sherborn — Vision

## What this is

Sherborn harvests taxonomic (biological) information from scientific literature and
other sources to build a structured, evidence-based database — feeding, initially,
the Drupal-based [arthropoda.net](https://arthropoda.net), a documentation project
for Venezuelan arthropods.

This is a multi-year idea, first prototyped with ChatGPT and moved to Claude Code
after repeated loss of direction in that earlier process. The lesson learned from
that experience shapes how this project is run: **build the core solid before
adding breadth.** See [roadmap.md](roadmap.md) for what that means in practice.

## Core philosophy

Extractors never produce facts directly. They produce **Claims** — typed,
confidence-scored, evidence-backed hypotheses — which only become validated
knowledge after review. Every claim keeps a traceable link back to the exact
document and node it came from.

```
Document -> Parser -> Extractors -> Claims -> Validation -> Knowledge
```

This distinction (claims vs. knowledge, evidence vs. assertion, confidence as a
first-class field) is what separates Sherborn from a simple "PDF in, JSON out"
extraction script. It matters specifically because taxonomic literature is full of
disagreement, revision, and synonymy — a name asserted in one 1978 paper may
conflict with the currently accepted name, and both facts are worth keeping, with
their evidence, rather than silently overwriting one with the other.

## Why "Sherborn"

The project is named after Charles Davies Sherborn (1861–1942), a British
zoologist and bibliographer who spent roughly 43 years compiling the *Index
Animalium* — a manual index of ~440,000 zoological names, each traced back to its
original publication, author, and date. He wasn't a prolific species describer or
explorer; his contribution was organizing the *provenance* of zoological
knowledge, which is exactly what this project automates for taxonomic claims.

Sherborn organized the world's zoological knowledge with paper, pencil, and a
lifetime of work. This project continues that mission with AI, while preserving
the same rigor, traceability, and evidentiary value.

## Design principle: one Document abstraction, many sources

Regardless of where a piece of literature comes from — a local PDF, a Google
search result, Archive.org, the Biodiversity Heritage Library, or eventually
handwritten museum notebooks — it is expected to flow through the same pipeline:

```
Raw Source -> Document Builder -> Document -> Extraction Pipeline
```

`DocumentBuilder` has exactly one responsibility: build a `Document` object from a
source. It does not extract taxa, interpret scientific names, clean text, run OCR,
or classify content. Format-specific builders (`MarkdownBuilder` today; future
`PDFBuilder`, `BHLBuilder`, `XMLBuilder`) each implement `build()` and return a
`Document`. This separation is what lets new sources be added later without
touching the extraction logic — see [roadmap.md](roadmap.md) for the sources
actually planned.

## Status

Early development. The core pipeline (Document model, Markdown lexer/builder,
taxon extractor, taxonomy gazetteer, bibliography/document-role classification) is
under active development against real Venezuelan arthropod literature. Everything
past that — LLM-assisted extraction, validation workflows, Drupal export,
additional document sources, handwriting recognition — is intentionally
undesigned until the core proves itself end-to-end. See
[roadmap.md](roadmap.md).
