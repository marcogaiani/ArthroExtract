# Sherborn

Sherborn is an AI-assisted platform for extracting structured, evidence-based
taxonomic knowledge from scientific literature.

Named after Charles Davies Sherborn, compiler of the *Index Animalium*.

## Core philosophy

Sherborn does not treat LLM or rule-based extractor output as fact. Extractors
produce **Claims** -- typed, confidence-scored, evidence-backed hypotheses --
which only become validated knowledge after review:

    Document -> Parser -> Extractors -> Claims -> Validation -> Knowledge

## Objectives

- Convert scientific PDFs into structured Markdown.
- Extract taxonomic names and nomenclatural information.
- Identify occurrences, hosts, localities and bibliographic data.
- Generate outputs for knowledge graphs, Drupal, CSV and BibTeX.
- Support biodiversity documentation projects such as Arthropoda.net.

## Status

Early development.
