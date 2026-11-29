from __future__ import annotations

import html
import re
from dataclasses import dataclass
from enum import Enum, auto

from sherborn.claims.models import Evidence, TaxonClaim
from sherborn.document.models import BulletList, Document, Heading, Paragraph
from sherborn.taxonomy.gazetteer import GazetteerMatchStatus, TaxonGazetteer
from sherborn.bibliography.document_roles import classify_document_roles
from sherborn.taxonomy.countries import (
    closing_country_range,
    find_countries,
    locality_countries,
)


class TaxonNameKind(Enum):
    GENUS = auto()
    SPECIES = auto()
    INCOMPLETE = auto()  # matched a fragment, e.g. name-only or author-only
    NOT_A_TAXON = auto()


# KNOWN_SECTION_LABELS is derived below, right after _SECTION_KIND_MAP,
# so the two can never drift out of sync again (a real bug found during
# testing: "Comentarios taxonómicos" was excluded from section grouping
# but NOT from taxon-name classification, since the two lists were
# defined and maintained separately).

# Docling sometimes fails to decode an "fi"/"fl" ligature glyph cleanly,
# leaving a run of whitespace where the glyph boundary should be -- e.g.
# "flavolineatus" comes out as "fl  avolineatus". A genuine word/sentence
# boundary is never a double space immediately after "fi"/"fl" with no
# intervening punctuation, so this is a safe, specific signal to rejoin --
# unlike a general double-space collapse (which happens separately below
# and isn't enough on its own: it leaves exactly one space, still enough
# to break every name regex's contiguous-word match). Real bug: "##
# Eurygerris fl  avolineatus (Champion, 1898)" classified as NOT_A_TAXON,
# so the species got zero claims, AND the block-scan for the PRECEDING
# species ran straight through into this one's own Material Examined/
# Distribution content instead of stopping there, corrupting it too. Only
# "fi"/"fl" confirmed against a real document so far; the other standard
# Latin ligatures (ffi, ffl, ff) may need adding if seen elsewhere.
_LIGATURE_SPLIT_RE = re.compile(r"(fi|fl)\s{2,}(?=[a-zëïöäüÀ-ÿ])")

# Docling/OCR sometimes turns a marginal status glyph at the start of a
# heading (original symbol unknown -- likely a dagger, checkbox, or
# similar marker in the source PDF's margin) into a single stray
# character with no word of its own attached -- e.g. "X Epitrix villosa
# HAROLD, 1876", "* Epitrix halophila n. sp.", "&amp; Epitrix ruderalis
# n. sp." (already unescaped to "&" by the time this runs). Real bug:
# 1978_Separata_194_docling.md has this on nearly every species heading,
# hiding ~10 species behind a token that sits before every name regex's
# `^` anchor. Distinguished from a genuine abbreviated genus ("T. lisus",
# a known real convention -- see docs/roadmap.md) by the missing period:
# an abbreviated genus is always "X." (letter + period), never a bare
# "X ". Only stripped when what immediately follows actually looks like
# "Genus species" (a Title-case word then a lowercase word), so an
# unrelated line starting with a real single capital letter isn't
# silently mutilated.
#
# The same glyph OCRs to a much wider variety of single characters than
# first thought -- confirmed real bug found auditing 1975_Separata_189_
# docling.md, where nearly every one of ~90 species headings carries one
# of ×, ‹, ›, ·, ~, +, a lowercase letter, a bare digit (no period -- "7
# Heikertingeria seminigra", distinct from a real numbered section like
# "2. Habrophorini..." which keeps its period and so isn't touched), or
# "<" (from an unescaped "&lt;"). Widened from the original [A-Z]/*/&
# alternation to cover all of them, still gated by the same "Genus
# species" lookahead as the sole safety net -- see docs/roadmap.md for
# why an even broader "any short token" version was rejected (numbered
# French/German section headings like "I. Caracteres du..." coincidentally
# share the same surface shape and must not be mistaken for this glyph).
_LEADING_ARTIFACT_RE = re.compile(
    # A symbol may touch the name ("*Parchicola"); a letter or digit may not.
    r"^(?:(?:[A-Za-z]|[0-9]+)\s+|[*&×‹›·~+<]\s*)"
    r"(?=[A-Z][a-zëïöäüÀ-ÿ]+\s+[a-zëïöäüÀ-ÿ])"
)

_SENSU_STRICTO_RE = re.compile(r"\s*\(\s*s\.\s*str\.\s*\)")

# Sometimes appended directly to a heading with no separating punctuation,
# e.g. "Canthon bicolor Castelnau, 1840 Fig. 15A" or "Digitonthophagus
# gazella Fig. 45A". Without this, the trailing text breaks every regex's
# `$` end-anchor and the whole line silently fails to match at all -- not
# even a low-confidence INCOMPLETE result. Real bug: 25 headings in one
# document alone were producing zero claims because of this.
#
# A second shape, added later: a trailing figure reference wrapped in its
# OWN parentheses, with multiple comma-separated ranges, appearing either
# after a plain "Genus species Author, Year" citation ("Antiteuchus
# bartletti Ruckes, 1964 (Figs. 112-118, 304)") or with NO author/year at
# all ("Antiteuchus rufitarsus (Figs. 55-61, 302)" -- its citation appears
# separately, in the next synonymy paragraph). At least 13 headings share
# this shape in cPcNLPnxTj3SNpMvfLBSvWb_docling.md alone. Real bug: with
# neither shape recognized, these headings classified as NOT_A_TAXON --
# and since _apply_venezuela_flags's block-scan only stops at a GENUS/
# SPECIES(/INCOMPLETE-with-genus) result, the PRECEDING species' scan ran
# straight through the invisible heading and swallowed the next species'
# entire redescription and material examined, including its real
# locality data. Confirmed: this is exactly how "Antiteuchus exiguus"
# (a real Brazil, Amazonas species) ended up with a bogus "VENEZUELA,
# Amazonas: Cerro da Neblina" record -- that locality is actually
# rufitarsus's own holotype, found by Marco checking the source PDF
# directly against the extracted claim.
_FIGURE_LIST_RE = (
    r"\d+[A-Za-z]?(?:[-–][A-Za-z0-9]+)?"
    r"(?:,\s*\d+[A-Za-z]?(?:[-–][A-Za-z0-9]+)?)*"
)
_TRAILING_FIGURE_RE = (
    r"(?:\s+Figs?\.\s*" + _FIGURE_LIST_RE + r"|"
    r"\s*\(\s*Figs?\.\s*" + _FIGURE_LIST_RE + r"\s*\))?"
)

# "Genus Ateuchus Weber, 1801" / "Genus Bdelyropsis Pereira et al. , 1960"
_GENUS_RE = re.compile(
    r"^Genus\s+(?P<genus>[A-Z][A-Za-zëïöäüÀ-ÿ']+)\s+"
    r"(?P<author>.+?),?\s*(?P<year>\d{4})" + _TRAILING_FIGURE_RE + r"$"
)

# Same shape as _GENUS_RE but with no literal "Genus" keyword -- the far
# more common convention in practice ("Propetes Walker, 1851",
# "Antiteuchus Dallas, 1851", "Acanthocephalini Stål, 1870").
#
# DANGEROUS without the Heading-only restriction at the call site: a
# bibliography line ("Harold E. 1868a. Monographie der gattung Canthon
# ...") has the identical "Word Author, Year" prefix. Across the 10-doc
# corpus this pattern matches 72 times, but ~65 of those are reference-
# list entries -- and references are always Paragraph nodes, never
# Headings, so requiring a Heading removes essentially all of them. Do
# not relax that check without re-running the count.
#
# Matches suprageneric ranks too, since they are structurally
# indistinguishable ("Coreinae Leach, 1815" is a subfamily,
# "Acanthocephalini Stål, 1870" a tribe). Rank comes from the suffix --
# see _RANK_BY_SUFFIX -- rather than recording every one of them as a
# genus, which would put wrong data in the claims table.
_BARE_SUPRASPECIFIC_RE = re.compile(
    r"^(?P<name>[A-Z][a-zëïöäüÀ-ÿ']{2,})\s+"
    r"(?P<author>[A-ZÀ-ÿ][^,]*?),?\s*(?P<year>\d{4})" + _TRAILING_FIGURE_RE + r"$"
)

# ICZN family-group endings. Only -inae/-ini are attested in this corpus;
# -idae/-oidea are included because they are the same convention and cost
# nothing, but have not been seen in a real heading here yet. Anything
# without one of these endings is treated as a genus.
_RANK_BY_SUFFIX = (
    ("oidea", "superfamily"),
    ("idae", "family"),
    ("inae", "subfamily"),
    ("ini", "tribe"),
)


def _suprageneric_rank(name: str) -> str:
    for suffix, rank in _RANK_BY_SUFFIX:
        if name.lower().endswith(suffix):
            return rank
    return "genus"


# Bare suprageneric heading with no author/year at all -- e.g. plain
# section dividers like "## Naucoridae" / "## Ambrysinae", as opposed to
# _BARE_SUPRASPECIFIC_RE's "Name Author, Year" shape. Safe to accept with
# nothing else on the line because real ICZN family-group suffixes
# (-idae/-inae/-ini/-oidea) are reserved for family-group names and never
# collide with a genus, species epithet, or ordinary section-heading
# word -- restricting to is_heading plus requiring _suprageneric_rank()
# to actually resolve (not fall through to the "genus" default) keeps
# this from firing on an unrelated bare capitalized heading.
#
# Real gap found via Marco's arthropoda.net test import: a genus whose
# ONLY appearance in a document is embedded in a species heading (no
# separate "Genus X Author, Year" banner of its own -- e.g.
# "## Australambrysus aguaro Sites, 2023" under "## Naucoridae" / "##
# Ambrysinae" in Canejoetal2026AnewspeciesofTenagobia_docling.md) had no
# ancestor data captured at all, so its species were exported with a
# parent_term that resolves nowhere on the real site -- imported as
# orphans at the classification tree's root instead of under their real
# family/subfamily.
_BARE_SUPRAGENERIC_NO_AUTHOR_RE = re.compile(r"^(?P<name>[A-Z][a-zëïöäüÀ-ÿ']{2,})$")

# Some catalogue-style titles state the paper's whole taxonomic scope
# once, parenthetically -- "The dung beetles of Venezuela (Coleoptera:
# Scarabaeidae: Scarabaeinae): catalogue..." -- with no corresponding
# in-body heading anywhere (unlike documents that use "## Family" / "##
# Subfamily" section dividers). Order is captured but never used --
# there's no suffix convention for order names safe enough to validate
# the way family/subfamily positions are below.
_TITLE_SUPRAGENERIC_RE = re.compile(
    r"\((?P<order>[A-Z][a-zëïöäüÀ-ÿ]+)"
    r"(?:\s*:\s*(?P<family>[A-Z][a-zëïöäüÀ-ÿ]+))?"
    r"(?:\s*:\s*(?P<subfamily>[A-Z][a-zëïöäüÀ-ÿ]+))?\)"
)

_SUPRAGENERIC_RANK_ORDER = ("superfamily", "family", "subfamily", "tribe")


def _suprageneric_from_title(title: str) -> dict[str, str]:
    """
    Seeds current_suprageneric (see TaxonExtractor.extract) from a title's
    parenthetical taxonomic scope -- the only ancestor signal available
    at all for a document like scarabaeidae_docling.md, which never
    repeats "Scarabaeidae"/"Scarabaeinae" as an in-body heading. Family
    and subfamily positions are only trusted when their own ICZN suffix
    actually matches the claimed rank, since the parenthetical convention
    isn't universal and a wrong guess would be worse than no ancestor.
    """
    match = _TITLE_SUPRAGENERIC_RE.search(title)
    if not match:
        return {}
    seed: dict[str, str] = {}
    family = match.group("family")
    if family and _suprageneric_rank(family) == "family":
        seed["family"] = family
    subfamily = match.group("subfamily")
    if subfamily and _suprageneric_rank(subfamily) == "subfamily":
        seed["subfamily"] = subfamily
    return seed


def _reset_finer_ranks(current: dict[str, str], rank: str) -> None:
    """A new heading at `rank` invalidates any narrower rank already
    tracked (e.g. a new Family heading means a previously tracked
    Subfamily/Tribe no longer applies), but leaves coarser ranks alone."""
    idx = _SUPRAGENERIC_RANK_ORDER.index(rank)
    for finer in _SUPRAGENERIC_RANK_ORDER[idx + 1 :]:
        current.pop(finer, None)


def _coarser_parent(current: dict[str, str], rank: str) -> str | None:
    """The nearest already-tracked rank coarser than `rank` -- e.g. a new
    Subfamily heading's own parent is the current Family, if tracked."""
    idx = _SUPRAGENERIC_RANK_ORDER.index(rank)
    for coarser in reversed(_SUPRAGENERIC_RANK_ORDER[:idx]):
        if coarser in current:
            return current[coarser]
    return None


def _narrowest_parent(current: dict[str, str]) -> str | None:
    """The most specific currently-tracked suprageneric rank -- what a
    genus first encountered right now should be parented to."""
    for rank in reversed(_SUPRAGENERIC_RANK_ORDER):
        if rank in current:
            return current[rank]
    return None

# "Agamopus lampros Bates, 1887"
# "Ateuchus aeneomicans (Harold, 1868)"
# "Ateuchus calcaratus"                      <- name only (incomplete)
# "Tenagobia ( Romanogobia ) bolivariana Canejo & Moreira, sp. nov."
#   -- optional subgenus between genus and species; docling sometimes
#      renders the parens with internal spaces, hence \s* inside them.
# "Dichotomius blancoi Nunes & Vaz-de-Mello 2019" -- comma before the year
# made optional; a real recovered heading (see convert_new_pdfs.py's
# formula-not-decoded fallback) dropped it in extraction while every
# similar heading nearby kept it -- an isolated OCR/text-extraction
# quirk, not a different citation convention.
_SPECIES_RE = re.compile(
    r"^(?P<genus>[A-Z][a-zëïöäüÀ-ÿ]+)"
    r"(?:\s*\(\s*(?P<subgenus>[A-Z][A-Za-zëïöäüÀ-ÿ]+)\s*\))?"
    # Must START with a real letter -- a bare run of hyphens ("-") alone
    # is not a species epithet. Real bug: a distribution-list fragment
    # like "Colombia - Venezuela", split by docling so only "Colombia -"
    # reached this node, matched as genus="Colombia" species="-" (the
    # old [a-zëïöäüÀ-ÿ\-]+ class allowed an all-hyphen "epithet"), and
    # became a bogus synonym claim under whatever real species preceded
    # it in the same synonymy zone.
    r"\s+(?P<species>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]*)"
    r"(\s+\((?P<paren_author>.+?),?\s*(?P<paren_year>\d{4})\)"
    r"|\s+(?P<author>[A-ZÀ-ÿ].+?),?\s*(?P<year>\d{4})"
    r")?" + _TRAILING_FIGURE_RE + r"$"
)

# Small-caps typesetting (docling/OCR renders it as literal all-uppercase,
# with no font-style info surviving) is a real, separate convention from
# the Title-case default above -- e.g. "BRASILAPHTHONA ANTHRACINA n. sp."
# in 1976_Separata_191_docling.md, where EVERY heading in the document is
# fully uppercase. Kept as its own regex rather than folded into
# _SPECIES_RE's character classes, and gated to is_heading=True at the
# call site (mirroring _BARE_SUPRASPECIFIC_RE's own is_heading
# restriction, same reason): an all-caps two-word run with no name regex
# to anchor it is common enough in section titles and reference blocks
# that this must not be tried against arbitrary paragraph text
# corpus-wide, only against a Heading node's own text. Matched
# genus/species text is re-cased to normal Title-case/lowercase in
# _classify_species_match before being stored, so exported
# scientific_name values are never left shouting.
#
# The trailing author/year group is MANDATORY here (unlike _SPECIES_RE's
# own optional one) -- real bug: with it optional, a bare two-all-caps-
# word heading with nothing else on the line (front-matter noise like
# "ZOOLOGISCHEN STAATSSAMMLUNG", the journal's own name, or "BEITRÄGE
# ZUR...") matched as an INCOMPLETE species, which in turn triggered a
# bogus "new genus" claim once TaxonExtractor started synthesizing
# implicit ancestors (see extract()). A real all-caps species heading
# without the "n. sp."/"sp. nov." marker (handled separately by
# _NEW_SPECIES_RE) always carries SOME author citation in this corpus,
# even when the year is missing (a bare author or "(Author)" with no
# year, e.g. "BRASILAPHTHONA EREDIA (BECHYNÉ)", is not yet supported by
# either this regex or _SPECIES_RE -- a separate, pre-existing gap, not
# a regression from this fix).
_ALLCAPS_SPECIES_RE = re.compile(
    r"^(?P<genus>[A-Z][A-ZÀ-Þ]{2,})"
    r"(?:\s*\(\s*(?P<subgenus>[A-Z][A-ZÀ-Þ]{2,})\s*\))?"
    r"\s+(?P<species>[A-ZÀ-Þ]{3,})"
    r"(\s+\((?P<paren_author>.+?),?\s*(?P<paren_year>\d{4})\)"
    r"|\s+(?P<author>[A-ZÀ-ÿ].+?),?\s*(?P<year>\d{4})"
    r")" + _TRAILING_FIGURE_RE + r"$"
)

# Fallback for when docling glues a species heading directly onto its own
# immediate synonymy citation with no line break in between -- e.g.
# "Eurygerris beieri (Drake y Harris, 1934) Gerris beieri Drake y Harris,
# 1934: 200. Eurygerris beieri Hungerford y Matsuda, 1958: 168." (the
# more common case is a genuine line break, which _SPECIES_RE's `$`
# anchor already handles fine). Deliberately requires an author AND year
# to be present -- unlike _SPECIES_RE, where that whole group is
# optional -- and does NOT anchor at the end of the line.
#
# On its own this is NOT enough to be safe: a normal, already-correctly-
# excluded synonymy-list paragraph -- the standard opening line of nearly
# every species account in the 2677-Article_Text/scarabaeidae corpus,
# e.g. "Anomiopus alexandrei Canhedo, 2006: 434 (original description).
# Type locality: ..." -- has EXACTLY this "genus species Author, Year:
# page (...)." shape too, just without a line break of its own either.
# An earlier version of this fix matched 110 of these in that document
# alone, each becoming a bogus duplicate claim AND breaking the preceding
# species' block scan (226 -> 340 claims, Venezuela-flagged 175 -> 79).
# The load-bearing safeguards are the two post-match checks in the caller
# (classify(), below) -- see there. The species min-length ({3,}, not the
# usual "+") is a third, narrower guard: without it a two-author citation
# like "Drake y Harris, 1934: 201." parses as genus="Drake", species="y"
# ("and" in Spanish, one letter), author="Harris" -- real Linnaean
# epithets are never 1-2 letters.
#
# Real bug: made Eurygerris beieri and Eurygerris atrekes entirely
# invisible in 12-Morales-3241 -- any further synonymy citations glued
# onto the same line still aren't split out, but the species itself is
# no longer silently dropped, and the block-scan for the PRECEDING
# species now correctly stops here instead of running through it. Only
# confirmed for regular species headings so far; a "Genus X Author, Year
# ...trailing" or "new species ...trailing" case hasn't been seen yet, so
# _GENUS_RE and _NEW_SPECIES_RE are unchanged.
_SPECIES_WITH_TRAILING_TEXT_RE = re.compile(
    r"^(?P<genus>[A-Z][a-zëïöäüÀ-ÿ]+)"
    r"(?:\s*\(\s*(?P<subgenus>[A-Z][A-Za-zëïöäüÀ-ÿ]+)\s*\))?"
    # Must start with a real letter -- see _SPECIES_RE's own comment.
    r"\s+(?P<species>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]{2,})"
    r"(?:\s+\((?P<paren_author>.+?),?\s*(?P<paren_year>\d{4})\)"
    r"|\s+(?P<author>[A-ZÀ-ÿ].+?),?\s*(?P<year>\d{4}))"
)

# "LeConte, 1859 Fig. 15B" -- author/year fragment with no name attached.
# Matched separately since it starts with a capitalized surname, not a
# binomial, and would otherwise be misread as a bare genus.
_AUTHOR_FRAGMENT_RE = re.compile(r"^[A-ZÀ-ÿ][\w.\-]*,\s*\d{4}\b")

# Maps the many section-label variants seen in the real corpus onto a
# small fixed set of section kinds, so downstream code doesn't need to
# know every literal label string. Covers English (EJT catalogue
# convention: standalone headings), Spanish (Neotropica convention:
# these are NEVER headings, only run-in labels -- see _INLINE_SECTION_RE
# below), and first-pass German/French/Portuguese translations.
#
# WARNING: only English and Spanish have been checked against a real
# document. German/French/Portuguese entries are standard taxonomic
# convention, not yet validated against actual docling output in those
# languages -- capitalization, exact phrasing, and inline-vs-heading
# placement may all differ once tested against a real document.
_SECTION_KIND_MAP = {
    # English
    "distribution": "distribution",
    "actual distribution": "distribution",
    "material examined": "material_examined",
    "type material": "material_examined",
    "type material examined": "material_examined",
    "material examined from venezuela in cemt": "material_examined",
    "additional material": "material_examined",
    "paratype": "material_examined",
    "paratypes": "material_examined",
    "holotype": "material_examined",
    "literature record": "literature",
    "literature records": "literature",
    "subregion of venezuela": "subregion",
    "subregions of venezuela": "subregion",
    "remarks": "remarks",
    # Spanish -- validated against a real document
    "distribución": "distribution",
    "distribución y microhábitats": "distribution",
    "material examinado": "material_examined",
    "otro material examinado": "material_examined",
    "comentarios taxonómicos": "remarks",
    # German -- UNVALIDATED, standard convention only
    "verbreitung": "distribution",
    "untersuchtes material": "material_examined",
    "typmaterial": "material_examined",
    "paratypen": "material_examined",
    "holotypus": "material_examined",
    "bemerkungen": "remarks",
    "anmerkungen": "remarks",
    # French -- UNVALIDATED, standard convention only
    "matériel examiné": "material_examined",
    "matériel type examiné": "material_examined",
    "remarques": "remarks",
    # Portuguese -- UNVALIDATED, standard convention only
    "distribuição": "distribution",
    "material examinado": "material_examined",  # same spelling as Spanish
    "material tipo examinado": "material_examined",
    "comentários": "remarks",
    "observações": "remarks",
}

# Headings that end a species block even though they aren't a
# recognized content section -- without this, the LAST species account
# in a document has no "next taxon" to stop at, and the block scan would
# otherwise run straight through Discussion/Acknowledgments/References,
# picking up unrelated text (found via real testing: a Discussion
# sentence about two different species leaked "Venezuela" into the
# preceding, unrelated species' block).
_BLOCK_TERMINATOR_HEADINGS = {
    "discussion",
    "acknowledgments",
    "acknowledgements",
    "authors' contributions",
    "author contributions",
    "references",
    "conclusion",
    "conclusions",
    # Organizational dividers within Results, not part of any species'
    # own account -- e.g. "## New records" following a "New species"
    # subsection.
    "new species",
    "new records",
    # Spanish -- validated against a real document
    "discusión",
    "agradecimientos",
    "literatura citada",
}
# e.g. "Distribution. This species is known only from..." or
# "Material examined : BRAZIL, ..." (note: real documents sometimes have
# a space before the colon -- OCR/docling artifact, not consistent).
# Longest labels first so "distribución y microhábitats" matches before
# the shorter "distribución" would truncate it.
_INLINE_SECTION_RE = re.compile(
    r"^(" + "|".join(sorted(_SECTION_KIND_MAP.keys(), key=len, reverse=True)) + r")"
    r"\s*[.:]\s*(.*)$",
    re.IGNORECASE,
)

# Every label recognized for section-grouping, PLUS front-matter labels
# that only need to be excluded from taxon classification (no content
# grouping needed for these). Single source of truth -- checked first in
# classify() so none of these are ever misread as a taxon name, and kept
# in lockstep with _SECTION_KIND_MAP so a label can't be excluded from one
# purpose but not the other.
KNOWN_SECTION_LABELS = set(_SECTION_KIND_MAP.keys()) | {
    "introduction",
    "material and methods",
    "results",
    "monograph",
    # Two-word capitalized+lowercase organizational dividers within a
    # Results section (e.g. splitting newly-described species from
    # records of already-known ones) -- would otherwise be misread as a
    # bare "Genus species" binomial by _SPECIES_RE, same failure mode as
    # "Literatura citada" below.
    "new species",
    "new records",
    # Spanish equivalents -- validated against a real document. Some of
    # these (e.g. "literatura citada") are two capitalized+lowercase words
    # and would otherwise be misread as a bare "Genus species" binomial by
    # _SPECIES_RE.
    "discusión",
    "agradecimientos",
    "literatura citada",
    # Cladistics/phylogenetics character-list headings -- same failure
    # mode again ("Male"/"Female" read as genus, "terminalia"/"words" as
    # species). Real bug: A_revised_morphology-based_phylogeny_of_Coccoderus
    # produced bogus INCOMPLETE claims for all three of these section
    # headings.
    "key words",
    "male terminalia",
    "female terminalia",
    # Footnote "* Corresponding author".
    "corresponding author",
}

# Some catalogues explicitly split their species list into reliability
# tiers -- observed convention (EJT-style regional checklist): an unlabeled
# main section (implicitly "certainly present"), then
# "II - Records to be confirmed for Venezuela", then
# "III - Erroneous records" (species the authors explicitly refute, whose
# surrounding text still says "Venezuela" a lot -- without this, those
# refuted species were being flagged mentions_venezuela=True, the opposite
# of what the paper says). Matched after stripping a leading roman-numeral
# section number, since that numbering isn't part of the label itself.
# Only ever escalates forward (I -> II -> III); no "back to confirmed"
# convention has been observed, so none is implemented.
_ROMAN_SECTION_PREFIX_RE = re.compile(r"^[IVXLCDM]+\s*[-–]\s*")
_UNCONFIRMED_SECTION_LABELS = {
    "records to be confirmed for venezuela",
    "records to be confirmed",
}
_ERRONEOUS_SECTION_LABELS = {
    "erroneous records",
}


def _reliability_for_heading(text: str) -> str | None:
    """None if this heading doesn't change the current reliability tier."""
    normalized = _ROMAN_SECTION_PREFIX_RE.sub("", re.sub(r"\s+", " ", text).strip()).lower()
    if normalized in _ERRONEOUS_SECTION_LABELS:
        return "erroneous"
    if normalized in _UNCONFIRMED_SECTION_LABELS:
        return "unconfirmed"
    return None


# "... Type locality: Venezuela: Bolívar: Río Caura, ..." -- captures up to
# the next period. Country is always the first token before the next colon.
# Multilingual (English/Spanish validated in practice; German/French/
# Portuguese are UNVALIDATED standard-convention guesses, same caveat as
# _SECTION_KIND_MAP above).
_TYPE_LOCALITY_RE = re.compile(
    r"(?:Type locality|Localidad t[íi]pica|Typuslokalit[äa]t|Localit[ée] type|"
    r"Localidade[ -]tipo)\s*:\s*([^.]+)\."
)

# Some documents (the whole Bechyné/Springlová de Bechyné Separata corpus,
# in both French and Spanish) never use a "Type locality:"-style label at
# all -- the account's very first sentence, right after the species
# heading, IS the type locality/material data, completely unlabeled
# ("Venezuela, Monagas: Caripe, 12-IX-1965 (F. Fernández Yépez...)."). Real
# bug found via Marco's manual review: this left every Venezuela-described
# species in these documents with described_from_venezuela unset (not
# even False), so venezuela_claims.csv came out completely empty even
# though the account plainly states Venezuela in its opening words.
# Deliberately anchored to the very start of the synonymy zone and to the
# literal word "Venezuela" (not a general country-name parser) -- a
# same-shaped sentence for any OTHER country is correctly left alone by
# this fallback, since only Venezuela-relevance is being detected here.
_BARE_LOCALITY_RE = re.compile(r"^Venezuela\b[^.]*\.")
_UNLABELED_LOCALITY_RE = re.compile(r"^VENEZUELA\b")


# "Belostoma zecai Stefanello, new species" / "... Stefanello sp. nov."
# "Tenagobia ( Romanogobia ) bolivariana Canejo & Moreira, sp. nov."
# "Theritas silma Martins, Faynel, & Robbins, new species" -- a three-author
#   list with INTERNAL commas. The author group was originally [^,]*?, which
#   stops at the first comma, so this whole heading failed to match and the
#   document (2016-MartinsFaynelRobbins) produced zero claims. Now allows
#   commas inside the group; the lazy quantifier plus the required
#   "new species"/"sp. nov." terminator still stops it running away.
# "Propetes sakakibara sp. nov." -- no author at all, so the whole author
#   group is optional. Safe because the "new species"/"sp. nov." marker is
#   what actually identifies this pattern, not the author.
# No year present at all -- the paper itself IS the original description,
# more reliable signal than year/author matching against doc metadata.
#
# The marker alternation is wrapped in a scoped `(?i:...)` instead of
# passing re.IGNORECASE to the whole compile -- a global flag also made
# every `[A-Z]` above match lowercase letters, silently deleting the
# "must start with a capital letter" safeguard the character classes were
# there to enforce. Real bug: a docling-glued dichotomous-key fragment
# that begins mid-sentence in lowercase ("ausente ou reduzido a uma
# pequena convexidade... A. beckerae sp. nov.") matched in full, with
# "ausente"/"ou" read as genus/species and the entire intervening key
# text as a bogus 300-character "authorship" -- in
# cPcNLPnxTj3SNpMvfLBSvWb_docling.md, confidence 1.0 (not even flagged
# for review). Scoping the flag to just the marker keeps "Sp. Nov." /
# "NEW SPECIES" case variants recognized without reopening this hole.
_NEW_SPECIES_RE = re.compile(
    # Genus alternates Title-case with the same small-caps-as-uppercase
    # shape _ALLCAPS_SPECIES_RE handles (see there) -- safe to fold
    # directly into this regex's own character class, unlike
    # _ALLCAPS_SPECIES_RE's own is_heading gating, because the mandatory
    # "n. sp."/"sp. nov." marker below already does all the same
    # false-positive-rejection work for this regex that is_heading does
    # for the bare/no-marker one.
    r"^(?P<genus>[A-Z][a-zëïöäüÀ-ÿ]+|[A-Z][A-ZÀ-Þ]{2,})"
    r"(?:\s*\(\s*(?P<subgenus>[A-Z][A-Za-zëïöäüÀ-ÿ]+)\s*\))?"
    # The trailing ",?" lets a bare epithet be followed directly by "n.
    # sp." with no author in between but a comma anyway ("Percolaspis
    # traumatologica, n. sp.") -- a distinct, French-journal-convention
    # sibling of the "epithet n. sp." (no comma) shape covered above.
    # Confirmed 10 real headings across the Separata corpus (e.g.
    # "Colaspis apochroma, n. sp.", "Trichospinthera gruneri, n. sp.").
    # Species group must start with a real letter -- see _SPECIES_RE's
    # own comment on the bare-hyphen bug this avoids.
    r"\s+(?P<species>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]*|[A-ZÀ-Þ]{3,}),?\s+"
    r"(?:(?P<author>[A-ZÀ-ÿ].*?),?\s*)?"
    # "n. sp." (occasionally "n.sp.") is the Bechyné/Springlova de Bechyné
    # convention used throughout the 1969-1978 Separata corpus -- 225+
    # headings there use it exclusively and NONE use "sp. nov.", so
    # without this alternative every new-species heading in that whole
    # batch classified as NOT_A_TAXON even once the OCR/text-layer
    # corruption bug (see convert_new_pdfs.py's force_full_page_ocr) was
    # fixed. Deliberately does NOT also match "n. subsp." (a trinomial,
    # handled separately by _NEW_SUBSPECIES_RE below) or "n. gen." (a
    # new-GENUS marker, a different heading shape entirely).
    r"(?i:new species|sp\.\s*nov\.?|spec\.\s*nov\.?|gen\.\s*et\s*sp\.\s*nov\.?|n\.\s*sp\.?)"
    + _TRAILING_FIGURE_RE + r"$"
)

# Trinomial sibling of _NEW_SPECIES_RE -- "Genus species subspecies n.
# subsp."/"nov. subsp." Real gap found via Marco's manual review of the
# Separata batch: "Acanthonycha jacobyi cojedenya n. subsp." was
# COMPLETELY invisible (not even an INCOMPLETE fragment), and the same
# corpus has at least 8 more real subspecies sharing this exact shape
# (e.g. "Dinaltica bogotana bucalis n. subsp.", "Neodiphaulaca
# janthinipennis mesotricha nov. subsp."). Deliberately does NOT attempt
# the OTHER subspecies convention seen in this same corpus -- an
# abbreviated-genus trinomial embedded inside a numbered bullet-list item
# rather than its own heading (e.g. "* 1. H. avila selene: ...") -- that
# needs bullet-list-aware parsing and abbreviated-genus expansion, a
# materially bigger feature than this heading-shaped regex; left as a
# known, documented gap (docs/roadmap.md).
_NEW_SUBSPECIES_RE = re.compile(
    r"^(?P<genus>[A-Z][a-zëïöäüÀ-ÿ]+|[A-Z][A-ZÀ-Þ]{2,})"
    r"(?:\s*\(\s*(?P<subgenus>[A-Z][A-Za-zëïöäüÀ-ÿ]+)\s*\))?"
    r"\s+(?P<species>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]*|[A-ZÀ-Þ]{3,})"
    r"\s+(?P<subspecies>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]*|[A-ZÀ-Þ]{3,}),?\s+"
    r"(?:(?P<author>[A-ZÀ-ÿ].*?),?\s*)?"
    r"(?i:n\.\s*subsp\.?|nov\.\s*subsp\.?|subsp\.\s*nov\.?)"
    + _TRAILING_FIGURE_RE + r"$"
)

# Monograph account headings that carry a status note after the name and
# no author/year: "Brachypnoea humeralis (nov. comb.)", "Maecolaspis lebasi
# s. lat.". Real gap in the Bechyne 1997 volumes. Both notes only ever mark
# an account's own opening line, so a line ending in one is never a synonym.
_ACCOUNT_NOTE_RE = re.compile(
    r"\s*(?:\(\s*(?P<comb>(?:n[.,]|nov\.)\s*comb\.?|nov\.\s*emend\.?)\s*\)"
    r"|(?P<lato>s\.\s*lat\.?))$"
)

# Footnote markers OCR glues to the end of a heading ("uniformis'\u00b04").
_TRAILING_FOOTNOTE_RE = re.compile(r"""(?<=[^\W\d_])["'\u201d\u00b0*]+\d*\.?$""")

# "Platyphora pura (Stal)" / "Calligrapha simillima Stal" -- author with no
# year. Headings only: any short capitalized line could look like this.
_YEARLESS_AUTHOR_RE = re.compile(
    r"^(?P<genus>[A-Z][a-z\u00eb\u00ef\u00f6\u00e4\u00fc]+)"
    r"\s+(?P<species>[a-z\u00eb\u00ef\u00f6\u00e4\u00fc\u00f1][a-z\u00eb\u00ef\u00f6\u00e4\u00fc\u00f1\-]{2,})"
    r"\s+(?:\(\s*(?P<paren_author>[A-Z][^\W\d_]+)\s*\)|(?P<author>[A-Z][^\W\d_]+))$"
)

# Trinomial with no "n. subsp." marker ("Brachypnoea atra atra"). Only
# trusted by TaxonExtractor when the epithet is repeated (nominate form) or
# the binomial has its own account in the same document -- three words alone
# are far too common in ordinary headings.
_UNMARKED_TRINOMIAL_RE = re.compile(
    r"^(?P<genus>[A-Z][a-z\u00eb\u00ef\u00f6\u00e4\u00fc]+)"
    r"(?:\s*\(\s*[A-Z][a-z]+\s*\))?"
    r"\s+(?P<species>[a-z\u00eb\u00ef\u00f6\u00e4\u00fc\u00f1\-]{3,})"
    r"\s+(?P<subspecies>[a-z\u00eb\u00ef\u00f6\u00e4\u00fc\u00f1\-]{3,})$"
)


# A hand-drawn cross beside a heading on an annotated copy is OCR'd as a
# lone symbol after the status marker ("n. sp. X", "(n. comb.) ^"). Only
# stripped directly after such a marker.
_PEN_MARK_RE = re.compile(
    r"(?P<marker>(?:comb\.?\s*\)|(?:sp|subsp)\.?))\s+[Xx<>^\u2039\u203a\u00d7*]$"
)

# A new nominate subspecies marked "n. sp." ("virginia virginia n. sp.").
_NEW_NOMINATE_RE = re.compile(
    r"^(?P<genus>[A-Z][a-z\u00eb\u00ef\u00f6\u00e4\u00fc]+)"
    r"\s+(?P<species>[a-z\u00eb\u00ef\u00f6\u00e4\u00fc\u00f1\-]{3,})"
    r"\s+(?P<subspecies>(?P=species)),?\s+(?i:n\.\s*sp\.?|sp\.\s*nov\.?)$"
)


# Genus banner abbreviated to "Gen.": "Gen. Strabala Chevrolat", "Gen.
# Lacpatica (Chevrolat i. 1.) n. gen.", "Gen. Lacpaticoides nov." -- and the
# bare "Rosalactica n. gen.". Headings only. Without these, the previous
# account's block scan ran on into the next genus.
_ABBREVIATED_GENUS_RE = re.compile(
    r"^(?:(?:Gen\.|G[ée]nero\s)\s*(?P<genus>[A-Z][a-zëïöäüÀ-ÿ]{2,})(?P<rest>(?:\s+.*)?)"
    r"|(?P<new_genus>[A-Z][a-zëïöäüÀ-ÿ]{2,})\s+(?:n\.\s*gen\.|gen\.\s*nov\.))$"
)

# Trinomial with an author and/or a status marker: "Lysathia aenea luctuosa
# Harold, 1876", "Lacpatica leocadia subatra Bechyné (nov. comb.)",
# "Paralacticoides bicarinata bicarinata nov.". Headings only.
_NOT_AN_EPITHET = (
    r"(?!(?:and|und|von|vom|zur|zum|der|die|das|del|las|los|the|from|con|des|aus|"
    r"for|sur|par|sensu)\b)"
)
_AUTHORED_TRINOMIAL_RE = re.compile(
    r"^(?P<genus>[A-Z][a-zëïöäüÀ-ÿ]+)"
    r"(?:\s*\(\s*(?P<subgenus>[A-Z][A-Za-zëïöäüÀ-ÿ]+)\s*\))?"
    r"\s+" + _NOT_AN_EPITHET +
    r"(?P<species>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]*[a-zëïöäüÀ-ÿ])"
    r"\s+" + _NOT_AN_EPITHET +
    r"(?P<subspecies>[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]{2,})"
    r"(?:\s+(?P<author>[A-ZÀ-Þ][^\W\d_]+(?:\s+(?:et|y|&)\s+[A-ZÀ-Þ][^\W\d_]+)?)"
    r"(?:\s*,\s*(?P<year>\d{4}))?)?"
    r"(?:\s*(?P<marker>\(\s*(?:n\.|nov\.)\s*comb\.\s*\)|nov\.|n\.\s*subsp\.))?$"
)

# "C. virkkii belemensis n. subsp." / "1. W. anisostila anisostila nov." --
# the genus is expanded from the last one seen with that initial.
_ABBREVIATED_NEW_TRINOMIAL_RE = re.compile(
    r"^(?:[1l]\.\s*)?(?P<initial>[A-Z])\.\s*"
    r"(?P<species>[a-zëïöäüÀ-ÿ\-]{3,})\s+(?P<subspecies>[a-zëïöäüÀ-ÿ\-]{3,})\s+"
    r"(?:nov\.|n\.\s*subsp\.)$"
)

# Second heading of an account docling split in two: a status marker or the
# author/year on its own, or the epithet following a lone genus.
_STATUS_FRAGMENT_RE = re.compile(
    r"^(?:n\.\s*(?:sp|subsp)\.|\(\s*(?:n\.|nov\.)\s*comb\.\s*\))$"
)
_AUTHOR_ONLY_FRAGMENT_RE = re.compile(
    r"^[A-ZÀ-Þl][^\W\d_]{3,}(?:\s*,\s*\d{4})?$"
)
_EPITHET_FRAGMENT_RE = re.compile(
    r"^[a-zëïöäüÀ-ÿ\-]{3,}\s+[A-ZÀ-Þ][^\W\d_]+\s*,\s*\d{4}$"
)
_NAME_WITHOUT_AUTHOR_RE = re.compile(
    r"^[A-Z][a-zëïöäüÀ-ÿ]+(?:\s+[a-zëïöäüÀ-ÿ][a-zëïöäüÀ-ÿ\-]+){1,2}$"
)

# A short line announcing a new taxon that no name pattern could read (a
# misprinted genus or "n. subps."). What follows belongs to that taxon.
_UNREAD_NEW_TAXON_RE = re.compile(
    r"""^(?:\d+['’]?\s*)?[A-Z][^\W\d_]*\.?\s.{0,80}"""
    r"""(?:\b(?:n|nov)\.\s*(?:sp|subsp|subps)|\(\s*(?:n\.|nov\.)\s*comb\.?\s*\))"""
    r"""\.?["'”°*²]*\d*\.?$"""
)

# Headings that open another account or genus but yield no claim: numbered or
# marked genus banners ("3. GEN. STRABALA") and geographic species headings
# ("Heikertingeria avila sp. geogr.").
_SECTION_OPENING_HEADING_RE = re.compile(
    r"^(?:\S{1,2}\s+){0,2}GEN\.\s|\bsp\.\s*geogr\.?$"
)

# "Roze 1955: 43" -- a literature citation, whose "(Venezuela: ...)" is not a
# locality list of the account.
_PAGE_CITATION_RE = re.compile(r"\b(?:1[6-9]|20)\d\d[a-z]?\s*:\s*\d")

# A dichotomous key couplet ("3(4) ...") or an entry closed by a dot leader.
# Text from here on describes other taxa than the account above.
_KEY_LINE_RE = re.compile(r"^(?:[-–]\s*)?\d{1,2}\s?\(\s?\d{1,2}\s?\)|(?:\.\s?){8,}")

# A locality list naming Venezuela and then a state: "Venezuela, Bolívar:
# ...", "Venezuela D.F.: ...", "(Venezuela: Aragua)".
_STATE_LOCALITY_RE = re.compile(
    r"(?:^|[.\-–(]\s*)Venezuela\s*,?\s*"
    r"(?:D\.\s?F\.\s*|[A-ZÀ-Ý][^:;().]{0,30})?:\s*[A-ZÀ-Ý0-9]"
)


def _is_continuation(first: str, second: str) -> bool:
    """Whether two adjacent headings are one account heading split in two."""
    if {first.lower(), second.lower()} & KNOWN_SECTION_LABELS:
        return False
    if _STATUS_FRAGMENT_RE.match(second):
        return bool(re.match(r"^[A-Z](?:\.|[a-zëïöäüÀ-ÿ]+)\s+[a-zëïöäüÀ-ÿ]", first))
    if _AUTHOR_ONLY_FRAGMENT_RE.match(second):
        return bool(_NAME_WITHOUT_AUTHOR_RE.match(first))
    if _EPITHET_FRAGMENT_RE.match(second):
        return bool(re.match(r"^[A-Z][a-zëïöäüÀ-ÿ]{3,}$", first))
    return False


@dataclass(slots=True)
class ClassifiedName:
    kind: TaxonNameKind
    text: str
    # Set for GENUS-kind names, where the rank may be suprageneric
    # ("subfamily"/"tribe", inferred from the name's suffix) rather than a
    # true genus; also set to "subspecies" for a SPECIES-kind trinomial
    # (see `subspecies` below and _NEW_SUBSPECIES_RE). None otherwise --
    # an ordinary binomial species-rank claim derives its rank from
    # `kind` alone, same as before.
    rank: str | None = None
    genus: str | None = None
    # Captured when present (e.g. "Tenagobia (Romanogobia) bolivariana")
    # but deliberately left out of the built scientific_name -- see
    # _build_scientific_name.
    subgenus: str | None = None
    species: str | None = None
    # Set only for a trinomial match (_NEW_SUBSPECIES_RE) -- the
    # subspecies epithet, appended to "genus species" in
    # _build_scientific_name to form the full trinomial.
    subspecies: str | None = None
    authorship: str | None = None
    year: int | None = None
    # True  = "Genus species Author, Year"   (original combination)
    # False = "Genus species (Author, Year)" (subsequent combination --
    #          species moved out of the genus it was originally described in)
    # None  = unknown (INCOMPLETE fragments, or genus-rank names, where
    #          the original/subsequent distinction doesn't apply the same way)
    original_combination: bool | None = None
    # True only when the heading itself says "new species"/"sp. nov." --
    # a much more reliable signal that THIS document is the original
    # description than year/author matching against document metadata.
    is_new_species: bool = False
    # True when the line carries a status note ("nov. comb.", "s. lat.") or
    # is a recognized subspecies account: it starts its own account even on a
    # Paragraph node, so it is never a synonym and ends the previous block.
    opens_account: bool = False


def _titlecase_taxon(word: str | None) -> str | None:
    """
    Re-cases a genus/subgenus token matched via the all-caps
    (small-caps-as-uppercase) regex alternatives back to normal Latin-name
    casing ("BRASILAPHTHONA" -> "Brasilaphthona") before it reaches a
    claim's scientific_name -- exported names should never shout, even
    though _ALLCAPS_SPECIES_RE and _NEW_SPECIES_RE's all-caps alternative
    both need the raw uppercase text to match in the first place. A no-op
    (returns word unchanged) whenever word isn't fully uppercase, so it's
    safe to call unconditionally on every match, all-caps or not. Species
    epithets use _lowercase_taxon instead -- never Title-case, per
    nomenclatural convention.
    """
    if word and word.isupper():
        return word[0] + word[1:].lower()
    return word


def _lowercase_taxon(word: str | None) -> str | None:
    """Species-epithet counterpart to _titlecase_taxon -- a shouty match
    ("ANTHRACINA") becomes fully lowercase ("anthracina"), never
    Title-case, since species epithets are never capitalized. No-op for
    an already-lowercase match."""
    if word and word.isupper():
        return word.lower()
    return word


def _classify_species_match(
    text: str, match: re.Match, *, allow_incomplete: bool
) -> ClassifiedName:
    """
    Shared by both _SPECIES_RE and _SPECIES_WITH_TRAILING_TEXT_RE -- same
    named groups, same paren-vs-plain author/year handling. The two
    regexes only differ in whether trailing content after the match is
    allowed, and whether a bare binomial with no author/year is a valid
    (INCOMPLETE) result or should fall through as NOT_A_TAXON --
    controlled here by allow_incomplete, since the open-ended trailing
    regex requires an author/year match by construction and should never
    reach the bare-binomial branch at all. Also shared by
    _ALLCAPS_SPECIES_RE (see classify()), which is why every captured
    name group is run through _titlecase_taxon here rather than at each
    call site.
    """
    genus = _titlecase_taxon(match.group("genus"))
    subgenus = _titlecase_taxon(match.group("subgenus"))
    species = _lowercase_taxon(match.group("species"))

    paren_author = match.group("paren_author")
    paren_year = match.group("paren_year")
    plain_author = match.group("author")
    plain_year = match.group("year")

    author = plain_author or paren_author
    year_str = plain_year or paren_year

    if author is None and year_str is None:
        # Bare binomial, no author/year attached -- e.g. the other half
        # of a split heading. Still useful (genus + species are known),
        # just flagged as incomplete for review.
        assert allow_incomplete
        return ClassifiedName(
            kind=TaxonNameKind.INCOMPLETE,
            text=text,
            genus=genus,
            subgenus=subgenus,
            species=species,
        )
    return ClassifiedName(
        kind=TaxonNameKind.SPECIES,
        text=text,
        genus=genus,
        subgenus=subgenus,
        species=species,
        authorship=author.strip() if author else None,
        year=int(year_str) if year_str else None,
        original_combination=paren_author is None,
    )


class TaxonHeadingClassifier:
    """
    Classifies a single line of text (from a Heading or Paragraph node) as
    a genus name, species name, an incomplete fragment, or not a taxon at
    all.

    Built against real docling markdown output, not a CommonMark spec --
    see conversation notes: species/genus/section labels can all render
    at the same heading level, and some genus lines never become headings
    at all, so this must inspect text content rather than node type/level.
    The one exception is is_heading, which _BARE_SUPRASPECIFIC_RE needs to
    stay safe -- see that pattern's comment.
    """

    def classify(self, raw_text: str, *, is_heading: bool = False) -> ClassifiedName:
        result = self._classify_name(raw_text, is_heading=is_heading)
        if result.kind is not TaxonNameKind.NOT_A_TAXON:
            return result

        # Fallbacks, only for lines nothing above recognized.
        text = result.text
        line = _PEN_MARK_RE.sub(r"\g<marker>", re.sub(r"\s+", " ", text))
        if is_heading:
            line = _TRAILING_FOOTNOTE_RE.sub("", line)
        note = _ACCOUNT_NOTE_RE.search(line)
        if note:
            line = line[: note.start()]
        if line != re.sub(r"\s+", " ", text):
            inner = self._classify_name(line, is_heading=is_heading)
            if inner.genus and inner.species:
                inner.text = text
                if note:
                    inner.opens_account = True
                    if note.group("comb") and "comb" in note.group("comb"):
                        inner.kind = TaxonNameKind.SPECIES
                        inner.original_combination = False
                return inner

        if is_heading:
            author_match = _YEARLESS_AUTHOR_RE.match(line)
            # "Materials and Methods" / "Results and Discussion" share the
            # shape; a conjunction is never a species epithet.
            if author_match and author_match.group("species") not in ("and", "und"):
                paren = author_match.group("paren_author")
                return ClassifiedName(
                    kind=TaxonNameKind.SPECIES,
                    text=text,
                    genus=author_match.group("genus"),
                    species=author_match.group("species"),
                    authorship=paren or author_match.group("author"),
                    original_combination=paren is None,
                )
        return result

    def classify_trinomial(self, raw_text: str) -> ClassifiedName | None:
        """An unmarked trinomial candidate -- the caller decides whether the
        document gives enough context to trust it."""
        text = html.unescape(raw_text).strip()
        line = _PEN_MARK_RE.sub(r"\g<marker>", re.sub(r"\s+", " ", text))
        line = _TRAILING_FOOTNOTE_RE.sub("", line)
        note = _ACCOUNT_NOTE_RE.search(line)
        if note:
            line = line[: note.start()]
        match = _UNMARKED_TRINOMIAL_RE.match(line)
        if not match:
            return None
        return ClassifiedName(
            kind=TaxonNameKind.SPECIES,
            text=text,
            rank="subspecies",
            genus=match.group("genus"),
            species=match.group("species"),
            subspecies=match.group("subspecies"),
            opens_account=True,
        )

    def _classify_name(self, raw_text: str, *, is_heading: bool) -> ClassifiedName:
        text = html.unescape(raw_text).strip()
        text = _LIGATURE_SPLIT_RE.sub(r"\1", text)
        # "(s. str.)" would hide the binomial from the artifact lookahead.
        unmarked = _SENSU_STRICTO_RE.sub("", text)
        stripped = _LEADING_ARTIFACT_RE.sub("", unmarked)
        if stripped != unmarked:
            text = _LEADING_ARTIFACT_RE.sub("", text) if unmarked == text else stripped
        normalized = re.sub(r"\s+", " ", text)
        # "(s. str.)" is not part of the name.
        normalized = _SENSU_STRICTO_RE.sub("", normalized)
        normalized = _PEN_MARK_RE.sub(r"\g<marker>", normalized)

        if normalized.lower() in KNOWN_SECTION_LABELS:
            return ClassifiedName(TaxonNameKind.NOT_A_TAXON, text)

        genus_match = _GENUS_RE.match(normalized)
        if genus_match:
            return ClassifiedName(
                kind=TaxonNameKind.GENUS,
                text=text,
                rank="genus",  # explicit "Genus X" keyword -- never suprageneric
                genus=genus_match.group("genus"),
                authorship=genus_match.group("author").strip(),
                year=int(genus_match.group("year")),
            )

        if is_heading:
            gen_match = _ABBREVIATED_GENUS_RE.match(normalized)
            if gen_match:
                year = re.search(r",\s*(\d{4})$", normalized)
                return ClassifiedName(
                    kind=TaxonNameKind.GENUS,
                    text=text,
                    rank="genus",
                    genus=gen_match.group("genus") or gen_match.group("new_genus"),
                    year=int(year.group(1)) if year else None,
                )

            trinomial = _AUTHORED_TRINOMIAL_RE.match(normalized)
            if trinomial and (trinomial.group("author") or trinomial.group("marker")):
                marker = trinomial.group("marker") or ""
                is_comb = "comb" in marker
                is_new = bool(marker) and not is_comb
                year = trinomial.group("year")
                return ClassifiedName(
                    kind=TaxonNameKind.SPECIES,
                    text=text,
                    rank="subspecies",
                    genus=trinomial.group("genus"),
                    subgenus=trinomial.group("subgenus"),
                    species=trinomial.group("species"),
                    subspecies=trinomial.group("subspecies"),
                    authorship=trinomial.group("author"),
                    year=int(year) if year else None,
                    original_combination=False if is_comb else (True if is_new else None),
                    is_new_species=is_new,
                    opens_account=True,
                )

        # Headings only -- reference-list entries share this exact shape.
        if is_heading:
            bare_match = _BARE_SUPRASPECIFIC_RE.match(normalized)
            # A year range is a term of office or a date span, not an
            # authorship ("Sociedad Venezolana ... Directiva 1997-1999").
            if bare_match and not re.search(r"\d{4}\s*[-\u2013]\s*\d{4}$", normalized):
                name = bare_match.group("name")
                return ClassifiedName(
                    kind=TaxonNameKind.GENUS,
                    text=text,
                    rank=_suprageneric_rank(name),
                    genus=name,
                    authorship=bare_match.group("author").strip(),
                    year=int(bare_match.group("year")),
                )

            no_author_match = _BARE_SUPRAGENERIC_NO_AUTHOR_RE.match(normalized)
            if no_author_match:
                name = no_author_match.group("name")
                rank = _suprageneric_rank(name)
                if rank != "genus":  # only accept a real ICZN family-group suffix
                    return ClassifiedName(
                        kind=TaxonNameKind.GENUS,
                        text=text,
                        rank=rank,
                        genus=name,
                    )

        if _AUTHOR_FRAGMENT_RE.match(normalized):
            # Author/year with no attached name -- other half of a species
            # heading split by a page-break artifact.
            return ClassifiedName(TaxonNameKind.INCOMPLETE, text)

        nominate_match = _NEW_NOMINATE_RE.match(normalized)
        if nominate_match:
            return ClassifiedName(
                kind=TaxonNameKind.SPECIES,
                text=text,
                rank="subspecies",
                genus=nominate_match.group("genus"),
                species=nominate_match.group("species"),
                subspecies=nominate_match.group("subspecies"),
                original_combination=True,
                is_new_species=True,
            )

        new_species_match = _NEW_SPECIES_RE.match(normalized)
        if new_species_match:
            # None when the heading carries no author at all ("Propetes
            # sakakibara sp. nov.") -- the "sp. nov." marker is what
            # identifies the pattern, so the author stays optional.
            new_species_author = new_species_match.group("author")
            return ClassifiedName(
                kind=TaxonNameKind.SPECIES,
                text=text,
                genus=_titlecase_taxon(new_species_match.group("genus")),
                subgenus=_titlecase_taxon(new_species_match.group("subgenus")),
                species=_lowercase_taxon(new_species_match.group("species")),
                authorship=new_species_author.strip() if new_species_author else None,
                year=None,  # not present in "new species"/"sp. nov." headings
                original_combination=True,  # a new species is always original
                is_new_species=True,
            )

        new_subspecies_match = _NEW_SUBSPECIES_RE.match(normalized)
        if new_subspecies_match:
            new_subspecies_author = new_subspecies_match.group("author")
            return ClassifiedName(
                kind=TaxonNameKind.SPECIES,
                text=text,
                rank="subspecies",
                genus=_titlecase_taxon(new_subspecies_match.group("genus")),
                subgenus=_titlecase_taxon(new_subspecies_match.group("subgenus")),
                species=_lowercase_taxon(new_subspecies_match.group("species")),
                subspecies=_lowercase_taxon(new_subspecies_match.group("subspecies")),
                authorship=new_subspecies_author.strip() if new_subspecies_author else None,
                year=None,
                original_combination=True,
                is_new_species=True,
            )

        # Heading-only, same reason as _BARE_SUPRASPECIFIC_RE above: an
        # all-caps two-word run with a plausible author/year attached is
        # common enough outside real species headings (references,
        # section titles) that this must not run against paragraph text
        # corpus-wide -- see _ALLCAPS_SPECIES_RE's own comment.
        if is_heading:
            allcaps_match = _ALLCAPS_SPECIES_RE.match(normalized)
            if allcaps_match:
                return _classify_species_match(text, allcaps_match, allow_incomplete=True)

        species_match = _SPECIES_RE.match(normalized)
        if species_match:
            # The plain (non-parenthetical) author group is a lazy `.+?`
            # with no upper bound, anchored only by "ends in 4 digits
            # then $" -- and $ means the true end of the WHOLE node text,
            # which for a Paragraph/BulletList can be an entire multi-
            # sentence block, not just one heading line. Real bug: a
            # bibliography paragraph beginning "Montes de Oca E. &
            # Halffter G. 1995. Daily and seasonal activities... https://
            # doi.org/10.1080/03946975.1995.10539277" matched IN FULL --
            # genus="Montes", species="de", and the entire ~250-character
            # rest of the citation (including its own embedded sentence
            # periods) captured as "authorship", with the DOI's own
            # trailing digits "9277" read as the year. Confidence 1.0,
            # not even flagged for review. Every genuine author fragment
            # actually seen in this corpus (e.g. "Nunes & Vaz-de-Mello",
            # "Martínez &amp; Martínez") is a bare surname list with no
            # internal period, so rejecting any plain-author match whose
            # captured text contains "." is a safe, well-evidenced guard
            # -- re-run this check across the corpus before relaxing it.
            plain_author = species_match.group("author")
            if plain_author is None or "." not in plain_author:
                return _classify_species_match(text, species_match, allow_incomplete=True)

        # Only tried once the strict full-line match above fails -- see
        # _SPECIES_WITH_TRAILING_TEXT_RE's own comment for why this one
        # requires an author/year and the strict one doesn't, and why
        # these two checks (not the regex alone) are what make it safe.
        trailing_match = _SPECIES_WITH_TRAILING_TEXT_RE.match(normalized)
        if trailing_match:
            remainder = normalized[trailing_match.end():]
            # 1. A fresh capitalized word must start immediately. This is
            #    what a docling-glued block boundary looks like -- the next
            #    citation begins with its own genus name ("...1934) Gerris
            #    beieri Drake..."). An ordinary synonymy-list opening line
            #    instead continues its own citation with a page locator or
            #    lowercase text (": 40 (original description).", "b, 2006)
            #    record"), and is correctly rejected here. This check does
            #    essentially all the discriminating work on the current
            #    corpus.
            # 2. The epithet must also reappear later in the text -- the
            #    signature of a synonymy list re-citing the same species
            #    under each subsequent combination. Redundant with (1) on
            #    every document seen so far, but guards a shape (1) would
            #    wrongly accept and that is everywhere in this corpus:
            #    "Genus species Author, Year Type locality: Brazil...",
            #    where the capitalized word after the year is section
            #    prose, not a second citation.
            if re.match(r"\s+[A-Z]", remainder) and re.search(
                r"\b" + re.escape(trailing_match.group("species")) + r"\b",
                remainder,
                re.IGNORECASE,
            ):
                return _classify_species_match(text, trailing_match, allow_incomplete=False)

        return ClassifiedName(TaxonNameKind.NOT_A_TAXON, text)


class TaxonExtractor:
    """
    Walks a Document's nodes and produces TaxonClaim instances for every
    genus/species name found in Heading or Paragraph nodes.

    If a TaxonGazetteer is supplied, each claim is checked against the
    arthropoda.net taxon CSV and annotated with whether the name is
    already known, a likely fuzzy variant of a known name, or new. For
    groups with sparse CSV coverage (e.g. Coleoptera today), "new" is
    the expected, useful outcome for most claims -- it is not a sign of
    a bad match.
    """

    def __init__(
        self,
        gazetteer: TaxonGazetteer | None = None,
        document_title: str | None = None,
        document_authors: list[str] | None = None,
        document_year: int | None = None,
        name_corrections: dict[str, str] | None = None,
    ) -> None:
        self._classifier = TaxonHeadingClassifier()
        self._gazetteer = gazetteer
        self._document_roles = classify_document_roles(document_title or "")
        self._document_authors = document_authors or []
        self._document_year = document_year
        self._name_corrections = name_corrections or {}
        self._title_suprageneric_seed = _suprageneric_from_title(document_title or "")

    def _merge_split_headings(self, classified: list) -> None:
        """Rejoin an account heading docling broke in two ("Capraita
        paramysia" / "n. sp."). The second node is emptied in place."""
        for i, (node, _, text) in enumerate(classified):
            if not isinstance(node, Heading):
                continue
            j = i + 1
            # A stray line end from the other column can fall between them.
            if (
                j < len(classified)
                and isinstance(classified[j][0], Paragraph)
                and len(classified[j][2].strip()) < 30
            ):
                j += 1
            if j >= len(classified) or not isinstance(classified[j][0], Heading):
                continue
            following, _, rest = classified[j]
            first = re.sub(r"\s+", " ", html.unescape(text)).strip()
            second = re.sub(r"\s+", " ", html.unescape(rest)).strip()
            if j > i + 1 and not _STATUS_FRAGMENT_RE.match(second):
                continue
            if not _is_continuation(first, second):
                continue
            joined = f"{first} {second}"
            result = self._classifier.classify(joined, is_heading=True)
            if (result.genus and result.species) or _ABBREVIATED_NEW_TRINOMIAL_RE.match(
                joined
            ):
                classified[i] = (node, result, joined)
                classified[j] = (following, None, "")

    def _expand_abbreviated_trinomials(self, classified: list) -> None:
        genera: dict[str, str] = {}
        for i, (node, result, text) in enumerate(classified):
            if result is None:
                continue
            if result.genus and (result.species or result.rank == "genus"):
                genera[result.genus[0]] = result.genus
                continue
            if not isinstance(node, Heading):
                continue
            match = _ABBREVIATED_NEW_TRINOMIAL_RE.match(
                re.sub(r"\s+", " ", html.unescape(text)).strip()
            )
            if match and match.group("initial") in genera:
                classified[i] = (
                    node,
                    ClassifiedName(
                        kind=TaxonNameKind.SPECIES,
                        text=text,
                        rank="subspecies",
                        genus=genera[match.group("initial")],
                        species=match.group("species"),
                        subspecies=match.group("subspecies"),
                        original_combination=True,
                        is_new_species=True,
                        opens_account=True,
                    ),
                    text,
                )

    def _resolve_trinomials(self, classified: list) -> None:
        """Upgrade unmarked trinomial headings in place, so they get claims
        and also end the preceding account's block scan."""
        binomials = {
            (r.genus, r.species)
            for _, r, _ in classified
            if r is not None and r.genus and r.species
        }
        for i, (node, result, text) in enumerate(classified):
            # A Paragraph qualifies only when it ends in a status note.
            if not isinstance(node, Heading) and not _ACCOUNT_NOTE_RE.search(
                _PEN_MARK_RE.sub(r"\g<marker>", re.sub(r"\s+", " ", text).strip())
            ):
                continue
            if result is None or result.kind is not TaxonNameKind.NOT_A_TAXON:
                continue
            candidate = self._classifier.classify_trinomial(text)
            if candidate:
                self._correct_name(candidate)
            if candidate and (
                candidate.species == candidate.subspecies
                or (candidate.genus, candidate.species) in binomials
            ):
                classified[i] = (node, candidate, text)

    def _correct_name(self, result: ClassifiedName) -> None:
        """Swap a confirmed printed variant for the accepted genus,
        binomial or trinomial. The evidence text keeps the spelling as printed."""
        result.genus = self._name_corrections.get(result.genus, result.genus)
        accepted = self._name_corrections.get(f"{result.genus} {result.species}")
        if accepted:
            genus, species = accepted.split()
            # A nominate subspecies repeats the species epithet.
            if result.subspecies == result.species:
                result.subspecies = species
            result.genus, result.species = genus, species
        accepted = self._name_corrections.get(
            f"{result.genus} {result.species} {result.subspecies}"
        )
        if accepted:
            result.genus, result.species, result.subspecies = accepted.split()

    def extract(self, document: Document) -> list[TaxonClaim]:
        # Pass 1: classify every Heading/Paragraph/BulletList node up front,
        # so block boundaries (next taxon name) can be found by lookahead.
        classified: list[tuple[object, ClassifiedName | None, str]] = []
        for node in document.nodes:
            if isinstance(node, Heading):
                text = node.text
            elif isinstance(node, Paragraph):
                text = node.text
            elif isinstance(node, BulletList):
                text = " ".join(node.items)
            else:
                classified.append((node, None, ""))
                continue
            classified.append(
                (
                    node,
                    self._classifier.classify(text, is_heading=isinstance(node, Heading)),
                    text,
                )
            )

        self._merge_split_headings(classified)
        self._expand_abbreviated_trinomials(classified)

        for _, result, _ in classified:
            if result is not None:
                self._correct_name(result)
        self._resolve_trinomials(classified)

        claims: list[TaxonClaim] = []
        current_genus: str | None = None
        # Family-group ancestor context, tracked as the walk encounters
        # bare suprageneric headings ("## Naucoridae" / "## Ambrysinae")
        # -- see _reset_finer_ranks/_coarser_parent/_narrowest_parent.
        # Seeded from the title for documents that state their scope only
        # once, parenthetically, with no in-body heading to hook onto.
        current_suprageneric: dict[str, str] = {}
        for rank in _SUPRAGENERIC_RANK_ORDER:
            name = self._title_suprageneric_seed.get(rank)
            if name is None:
                continue
            claims.append(
                _build_implicit_ancestor_claim(
                    name,
                    rank=rank,
                    parent_name=_coarser_parent(current_suprageneric, rank),
                    document=document,
                    node_id=document.id,
                    evidence_text=(
                        f"(inferred from the document title's parenthetical "
                        f"taxonomic scope: {name!r})"
                    ),
                    gazetteer=self._gazetteer,
                )
            )
            current_suprageneric[rank] = name
        # Genus names that already have their own claim -- either an
        # explicit heading of their own, or a synthesized one (see below)
        # -- so a genus is never synthesized twice.
        seen_genus_names: set[str] = set()
        # Same idea, one rank up: binomials that already have their own
        # species-level claim, so a later trinomial (subspecies) referring
        # to the same binomial doesn't get a redundant synthesized one.
        seen_species_names: set[str] = set()
        # Scientific name of the most recent Heading-level species account
        # while still inside its synonymy block (before its first
        # recognized content section) -- any bare name found on a
        # Paragraph/BulletList node in that span is a synonym combination
        # of this name, not an independent species. None outside any such
        # span.
        synonymy_zone_heading: str | None = None
        # See _reliability_for_heading -- only changes on documents that
        # use this tiering convention at all; "confirmed" is the correct
        # default everywhere else.
        current_reliability = "confirmed"

        for i, (node, result, text) in enumerate(classified):
            if result is None or result.kind is TaxonNameKind.NOT_A_TAXON:
                if isinstance(node, Heading):
                    new_reliability = _reliability_for_heading(text)
                    if new_reliability is not None:
                        current_reliability = new_reliability
                if synonymy_zone_heading is not None and _is_section_boundary(
                    node, result, text
                ):
                    synonymy_zone_heading = None
                continue

            # A bare "Author, Year: page." fragment with no attached name
            # (matched by _AUTHOR_FRAGMENT_RE) carries no taxonomic name at
            # all -- it's a synonymy citation, not a species. It's already
            # captured as text in the parent species' synonymy_text via
            # _apply_venezuela_flags, so it doesn't need its own claim.
            if result.kind is TaxonNameKind.INCOMPLETE and not result.genus:
                continue

            # Only a true genus may become the fallback parent for later
            # species -- a tribe/subfamily heading must not be recorded as
            # some species' parent genus.
            if result.kind is TaxonNameKind.GENUS and result.rank == "genus":
                current_genus = result.genus
                seen_genus_names.add(result.genus.lower())

            scientific_name = _build_scientific_name(result)

            # Synonymy lists often restate the accepted name itself partway
            # through (e.g. citing when the current combination was first
            # used), on its own paragraph line with no author attached --
            # same name as the heading, not a new or synonym claim. Its
            # citation text is already captured in synonymy_text.
            if (
                synonymy_zone_heading is not None
                and not isinstance(node, Heading)
                and not result.opens_account
                and scientific_name == synonymy_zone_heading
            ):
                continue

            # A bare binomial restated inside its own nominate subspecies'
            # synonymy is neither a synonym nor a second account.
            if (
                synonymy_zone_heading is not None
                and not isinstance(node, Heading)
                and not result.opens_account
                and synonymy_zone_heading
                == f"{scientific_name} {scientific_name.split()[-1]}"
            ):
                continue

            confidence = 1.0 if result.kind in (
                TaxonNameKind.GENUS,
                TaxonNameKind.SPECIES,
            ) else 0.4  # INCOMPLETE: flagged low, needs manual review

            # A "n. sp."/"nov. comb."/"s. lat." line announces its own
            # account. Real bug: docling leaves many of these as Paragraphs,
            # so new species were filed as synonyms of the species above.
            is_synonym = (
                synonymy_zone_heading is not None
                and not isinstance(node, Heading)
                and not result.is_new_species
                and not result.opens_account
                and scientific_name != synonymy_zone_heading
            )

            if result.kind is TaxonNameKind.GENUS:
                if result.rank == "genus":
                    parent_name = _narrowest_parent(current_suprageneric)
                else:
                    # A suprageneric heading's own parent is the nearest
                    # coarser rank already tracked (e.g. Ambrysinae's
                    # parent is Naucoridae, if a Family heading came
                    # first) -- computed BEFORE this heading updates the
                    # tracker below, so it never parents to itself.
                    parent_name = _coarser_parent(current_suprageneric, result.rank)
                    current_suprageneric[result.rank] = result.genus
                    _reset_finer_ranks(current_suprageneric, result.rank)
            elif is_synonym:
                # Listed within another species' synonymy block -- its
                # parent is that species' currently accepted name, not a
                # genus.
                parent_name = synonymy_zone_heading
            else:
                if result.subspecies:
                    # A subspecies' parent is the binomial (Genus species),
                    # not the bare genus -- matches the arthropoda.net
                    # master vocabulary's own convention, where a
                    # Subspecies row's parent_term is always the species
                    # (see sherborn/taxonomy/parent_guid_resolver.py).
                    binomial = _binomial_name(result)
                    parent_name = binomial
                    if binomial and binomial.lower() not in seen_species_names:
                        claims.append(
                            _build_implicit_ancestor_claim(
                                binomial,
                                rank="species",
                                parent_name=result.genus,
                                document=document,
                                node_id=node.id,
                                evidence_text=(
                                    f"(inferred: {binomial!r} has no standalone "
                                    "heading of its own in this document, only "
                                    "appears embedded in a subspecies heading)"
                                ),
                                gazetteer=self._gazetteer,
                            )
                        )
                        seen_species_names.add(binomial.lower())
                else:
                    # Always prefer the genus parsed directly from this
                    # name's own binomial -- current_genus (the most
                    # recent "Genus X Author, Year" heading) is a stale,
                    # document-order-based signal that can outlive its
                    # actual scope. Real bug found in
                    # scarabaeidae_docling.md: a "Records to be confirmed
                    # for Venezuela" section lists species from several
                    # genera under one old "Genus Anisocanthon..." heading
                    # with no per-genus subheadings, so every later
                    # species (e.g. "Canthidium basipunctatum") was
                    # wrongly parented to Anisocanthon. current_genus is
                    # kept only as a fallback for the (currently
                    # unobserved) case where a claim has no genus of its
                    # own.
                    parent_name = result.genus or current_genus

                # A genus whose ONLY appearance anywhere in the document
                # is embedded in a species heading (no standalone "Genus
                # X Author, Year" banner of its own -- the Naucoridae/
                # Ambrysinae paper's convention) never goes through the
                # GENUS branch above, so it needs its own claim
                # synthesized here, or it has no ancestor data at all on
                # export -- see _BARE_SUPRAGENERIC_NO_AUTHOR_RE's comment.
                #
                # Restricted to real SPECIES-kind matches -- NOT
                # INCOMPLETE fragments. Real bug: _ALLCAPS_SPECIES_RE's
                # bare two-all-caps-word match for non-taxonomic front
                # matter ("ZOOLOGISCHEN STAATSSAMMLUNG", a journal's own
                # name) classifies as INCOMPLETE (no author/year), and was
                # compounding into a bogus "new genus" claim once this
                # synthesis existed at all -- a genuinely uncertain,
                # needs-review fragment shouldn't also manufacture a new
                # Drupal-bound taxonomy term.
                if (
                    result.kind is TaxonNameKind.SPECIES
                    and result.genus
                    and result.genus.lower() not in seen_genus_names
                ):
                    claims.append(
                        _build_implicit_ancestor_claim(
                            result.genus,
                            rank="genus",
                            parent_name=_narrowest_parent(current_suprageneric),
                            document=document,
                            node_id=node.id,
                            evidence_text=(
                                f"(inferred: {result.genus!r} has no standalone "
                                "heading of its own in this document, only "
                                "appears embedded in a species heading)"
                            ),
                            gazetteer=self._gazetteer,
                        )
                    )
                    seen_genus_names.add(result.genus.lower())

                if (
                    result.kind is TaxonNameKind.SPECIES or result.opens_account
                ) and not result.subspecies:
                    seen_species_names.add(scientific_name.lower())

            claim = TaxonClaim(
                scientific_name=scientific_name,
                # result.rank carries the suffix-inferred rank for bare
                # suprageneric headings ("tribe"/"subfamily") on GENUS-kind
                # names, and "subspecies" for a SPECIES-kind trinomial
                # (_NEW_SUBSPECIES_RE) -- an ordinary binomial leaves it
                # None, defaulting to "species".
                rank=(result.rank or "genus")
                if result.kind is TaxonNameKind.GENUS
                else (result.rank or "species"),
                authorship=result.authorship,
                # "new species"/"sp. nov." headings carry no year of their
                # own -- the document's own year applies directly, no
                # fragile author-matching needed for this case.
                year=result.year if result.year is not None else (
                    self._document_year if result.is_new_species else None
                ),
                original_combination=result.original_combination,
                parent_name=parent_name,
                confidence=confidence,
                extractor="TaxonExtractor",
                taxonomic_status="synonym" if is_synonym else None,
            )
            claim.evidence.append(
                Evidence(
                    document_id=document.id,
                    node_id=node.id,
                    text=result.text,
                )
            )

            # A bare "Genus species" Heading with no author/year on the
            # line (monograph convention: author/year/citation sits in the
            # next paragraph) is INCOMPLETE but still a real binomial, so
            # it gets a gazetteer lookup too -- otherwise it can never be
            # matched as known/new. Its confidence stays 0.4.
            if self._gazetteer is not None and (
                result.kind in (TaxonNameKind.GENUS, TaxonNameKind.SPECIES)
                or (
                    result.kind is TaxonNameKind.INCOMPLETE
                    and (isinstance(node, Heading) or result.opens_account)
                    and result.genus
                    and result.species
                )
            ):
                lookup = self._gazetteer.lookup(scientific_name, claim.rank)
                claim.gazetteer_status = lookup.status.name.lower()
                if lookup.matched_records:
                    claim.gazetteer_match = ", ".join(
                        sorted({r.term_name for r in lookup.matched_records})
                    )
                if lookup.score is not None:
                    claim.gazetteer_score = lookup.score

            # A synonym listed inside another species' synonymy block isn't
            # its own account -- it has no Material Examined/Distribution
            # of its own to scan for. A subspecies account is structurally
            # identical to a species one (its own synonymy list, type
            # locality, etc.) and must be scanned the same way -- real
            # bug: with this gated to "species" only, EVERY subspecies
            # claim got mentions_venezuela=False unconditionally (the
            # flags stayed unset, never even attempted), so none could
            # ever reach venezuela_claims.csv or the Drupal export
            # regardless of what its own account actually said.
            if claim.rank in ("species", "subspecies") and not is_synonym:
                claim.venezuela_reliability = current_reliability
                _apply_venezuela_flags(
                    claim, classified, i, is_new=result.is_new_species
                )

                any_venezuela = any(
                    (
                        claim.described_from_venezuela,
                        claim.material_examined_venezuela,
                        claim.broad_distribution_venezuela,
                        claim.literature_venezuela,
                    )
                )
                # Applies regardless of confidence -- an INCOMPLETE
                # fragment (confidence 0.4, e.g. a species missing its
                # author/year from a page-split) still gets a
                # document_role if it has real Venezuela evidence. The
                # confidence field itself is what flags it for manual
                # review, not exclusion from role tagging.
                if any_venezuela or result.is_new_species:
                    # Base roles from the document's title never include
                    # "original_description" for a species that isn't
                    # THIS species' own new description -- a title saying
                    # "new species" describes ONE species in the paper,
                    # not every Venezuela-flagged species in it. Demote
                    # to "record" (or whatever else the title implies)
                    # unless one of the two checks below applies.
                    roles = [r for r in self._document_roles if r != "original_description"]
                    if not roles:
                        roles = ["record"]
                    # Direct, reliable signal: the heading itself said
                    # "new species"/"sp. nov." -- no need for fragile
                    # year/author matching against document metadata.
                    if result.is_new_species:
                        roles = ["original_description"]
                    # Fallback override for species without that explicit
                    # marker: if this species' own authorship year matches
                    # the document's year and its surname appears among
                    # the document's authors, THIS document is still the
                    # original description of that species.
                    elif (
                        claim.year is not None
                        and self._document_year is not None
                        and claim.year == self._document_year
                        and claim.authorship
                        and any(
                            _surname_in(claim.authorship, author)
                            for author in self._document_authors
                        )
                    ):
                        roles = ["original_description"]
                    claim.document_roles = roles

            # A species account -- Heading OR a bare "Genus species
            # (Author, Year)" Paragraph that IS the account's own opening
            # line -- opens (or re-opens) a synonymy zone: names found on
            # Paragraph/BulletList nodes before the next recognized
            # section belong to this account's synonymy list, not to a
            # new species. Originally Heading-only, on the assumption
            # that every species account gets its own heading. Real bug:
            # cPcNLPnxTj3SNpMvfLBSvWb_docling.md has "Antiteuchus mixtus
            # (Fabricius, 1787)" and "Antiteuchus macraspis (Perty, 1834)"
            # as plain Paragraphs (docling dropped their "##" markup,
            # inconsistently -- most other species accounts in the same
            # document DO get one). Since the zone never (re)opened,
            # their own real junior synonyms just after them ("Dinocoris
            # macraspis", "Mecistorhinus (Mecistorhinus) unicolor") fell
            # outside any zone and became bogus independent species
            # claims instead of synonyms. Not Heading-gated any more --
            # `claim.rank == "species"` already implies the ENTIRE node
            # text matched one of the anchored `^...$` name regexes with
            # nothing else on the line, which is already indistinguishable
            # from a heading in practice; a mid-paragraph mention could
            # never satisfy that on its own.
            #
            # `and not is_synonym` is required -- without it, a synonym
            # citation that itself happens to carry its own author/year
            # (e.g. "Ontherus mirandai Pereira, 1954b: 461 (original
            # description)...") would re-open the zone under ITS OWN
            # name, and the very next real mention of the true accepted
            # name would then be misread as a synonym OF that synonym.
            # Real bug found writing this fix, in
            # 2677-Article_Text-11743-1-10-20241010_docling.md: "Ontherus
            # lichyi" (the accepted name, already its own Heading earlier)
            # got reclassified as taxonomic_status=synonym of "Ontherus
            # mirandai" (one of its own junior synonyms) purely because
            # the synonym's citation reopened the zone. Headings are
            # unaffected either way, since is_synonym is already always
            # False there by construction (see its own condition above).
            if claim.rank in ("species", "subspecies") and not is_synonym:
                synonymy_zone_heading = scientific_name

            claims.append(claim)

        # A species synthesized from a subspecies line is redundant when its
        # own account turns up later (reading order is not guaranteed).
        accounts = {
            c.scientific_name
            for c in claims
            if c.rank == "species" and c.extractor == "TaxonExtractor"
        }
        claims = [
            c
            for c in claims
            if not (
                c.rank == "species"
                and c.extractor == "TaxonExtractor.implicit_ancestor"
                and c.scientific_name in accounts
            )
        ]
        self._inherit_subspecies_venezuela(claims)
        return claims

    def _inherit_subspecies_venezuela(self, claims: list[TaxonClaim]) -> None:
        """A species occurs in Venezuela if any of its subspecies does
        (curator's rule). Synonyms and refuted records pass nothing up, and
        a species the authors refute stays refuted."""
        records: dict[str, list[TaxonClaim]] = {}
        for claim in claims:
            if (
                claim.rank == "subspecies"
                and claim.taxonomic_status != "synonym"
                and claim.venezuela_reliability != "erroneous"
                and _has_venezuela_evidence(claim)
            ):
                records.setdefault(claim.parent_name, []).append(claim)

        for claim in claims:
            children = records.get(claim.scientific_name)
            if (
                not children
                or claim.rank != "species"
                or claim.taxonomic_status == "synonym"
                or claim.venezuela_reliability == "erroneous"
            ):
                continue
            # The species' own record, if any, keeps its own reliability.
            if not _has_venezuela_evidence(claim):
                claim.venezuela_reliability = (
                    "confirmed"
                    if any(c.venezuela_reliability == "confirmed" for c in children)
                    else "unconfirmed"
                )
            claim.subspecies_venezuela = sorted({c.scientific_name for c in children})
            if not claim.document_roles:
                roles = [r for r in self._document_roles if r != "original_description"]
                claim.document_roles = roles or ["record"]


def _has_venezuela_evidence(claim: TaxonClaim) -> bool:
    """Venezuela evidence in the claim's own account."""
    return any(
        (
            claim.described_from_venezuela,
            claim.material_examined_venezuela,
            claim.broad_distribution_venezuela,
            claim.literature_venezuela,
        )
    )


def _build_implicit_ancestor_claim(
    name: str,
    *,
    rank: str,
    parent_name: str | None,
    document: Document,
    node_id,
    evidence_text: str,
    gazetteer: TaxonGazetteer | None,
) -> TaxonClaim:
    """
    A claim for an ancestor the document never states as its own explicit
    "Name Author, Year" heading -- either a genus only ever seen embedded
    in a species heading, or a family/subfamily read off the document
    title rather than an in-body heading. Authorship/year are left unset
    since the document never gives them standalone; that's a real gap for
    manual review, hence the lower confidence rather than the 1.0 given
    to an actual heading match.
    """
    claim = TaxonClaim(
        scientific_name=name,
        rank=rank,
        parent_name=parent_name,
        confidence=0.5,
        extractor="TaxonExtractor.implicit_ancestor",
    )
    claim.evidence.append(
        Evidence(document_id=document.id, node_id=node_id, text=evidence_text)
    )
    if gazetteer is not None:
        lookup = gazetteer.lookup(name, rank)
        claim.gazetteer_status = lookup.status.name.lower()
        if lookup.matched_records:
            claim.gazetteer_match = ", ".join(
                sorted({r.term_name for r in lookup.matched_records})
            )
        if lookup.score is not None:
            claim.gazetteer_score = lookup.score
    return claim


def _is_section_boundary(node: object, result: ClassifiedName | None, text: str) -> bool:
    """
    True if this node marks a recognized content section (Material
    Examined, Distribution, etc., whether as a standalone heading or an
    inline "Label. ..." paragraph) or back matter (Discussion/References/
    etc.) -- any of which end a synonymy zone. Mirrors the boundary checks
    in _apply_venezuela_flags, kept separate since it answers a different
    question (does the *zone* end here) rather than building content text.
    """
    if result is None:
        return False

    clean_text = html.unescape(text)
    collapsed = re.sub(r"\s+", " ", clean_text).strip()
    normalized = collapsed.lower()

    if isinstance(node, Heading) and normalized in _BLOCK_TERMINATOR_HEADINGS:
        return True

    if result.kind is TaxonNameKind.NOT_A_TAXON:
        if normalized in _SECTION_KIND_MAP:
            return True
        if _INLINE_SECTION_RE.match(collapsed):
            return True

    return False


def _apply_venezuela_flags(
    claim: TaxonClaim, classified: list, start_index: int, *, is_new: bool = False
) -> None:
    """
    Walk the block of nodes following a species-level claim (up to but not
    including the next taxon-name node) and fill in:
      - type_locality_text / described_from_venezuela
      - material_examined_text / material_examined_venezuela
      - distribution_text / broad_distribution_venezuela
      - literature_text / literature_venezuela

    The block always starts with the synonymy list (where "Type locality:"
    lives) before any section heading appears, so text collected before
    the first recognized section heading is treated as synonymy content.
    """
    section_texts: dict[str, list[str]] = {}
    current_section = "synonymy"
    new_type_locality: str | None = None
    genera = {r.genus for _, r, _ in classified if r is not None and r.genus}
    countries: dict[str, None] = {}

    for node, result, text in classified[start_index + 1:]:
        if result is not None and (
            result.kind in (TaxonNameKind.GENUS, TaxonNameKind.SPECIES)
            or result.opens_account
            # An INCOMPLETE Heading still marks the start of a new taxon
            # entry as long as a genus was actually parsed -- a species
            # heading missing its own author/year (its citation given
            # separately in the next paragraph, e.g. "Antiteuchus
            # rufitarsus (Figs. 55-61, 302)") was invisible to this
            # check, so the block-scan ran straight through it -- see
            # _TRAILING_FIGURE_RE's comment for the real bug this caused.
            #
            # Restricted to Heading nodes -- NOT any bare INCOMPLETE
            # mention with a genus. Real bug found testing this fix: a
            # bare synonym-citation fragment on a Paragraph/BulletList
            # (docling splits "Ontherus mirandai - Pereira & Martínez
            # 1960: 49 (cited as synonym of Ontherus lichyi)." into three
            # pieces around the two italicized names) also has
            # kind=INCOMPLETE with a genus, but it's restating a name
            # from within the CURRENT species' own synonymy list, not
            # starting a new one. Without the Heading restriction, this
            # stopped Ontherus lichyi's own block-scan several nodes
            # before it ever reached its real Material Examined section,
            # deleting its genuine "VENEZUELA - 1 ..." locality data.
            or (
                result.kind is TaxonNameKind.INCOMPLETE
                and result.genus
                and isinstance(node, Heading)
            )
        ):
            break  # reached the next taxon -- block ends here

        clean_text = html.unescape(text)
        # Docling frequently inserts an extra internal space or two inside
        # a multi-word label (e.g. "Material  examinado", "Distribución  y
        # microhábitats") -- collapsed once here and reused for both the
        # exact heading-label check and the inline-label regex below.
        # Real bug: _INLINE_SECTION_RE was being matched against the
        # uncollapsed text, so any doubled-space label silently failed to
        # match at all, and its content fell through to whatever section
        # was already active (usually "synonymy") instead of switching to
        # "material_examined"/"distribution" -- affecting most documents
        # in the corpus, not just one.
        collapsed = re.sub(r"\s+", " ", clean_text).strip()
        normalized = collapsed.lower()

        if isinstance(node, Heading) and normalized in _BLOCK_TERMINATOR_HEADINGS:
            break  # back matter (Discussion/References/etc.) -- block ends here

        if _KEY_LINE_RE.search(collapsed) or _UNREAD_NEW_TAXON_RE.match(collapsed):
            break
        if isinstance(node, Heading) and _SECTION_OPENING_HEADING_RE.search(collapsed):
            break

        # A bare trinomial line of a genus the document treats, too thin to
        # claim, still opens another taxon's text.
        trinomial = _UNMARKED_TRINOMIAL_RE.match(collapsed)
        if trinomial and trinomial.group("genus") in genera:
            break

        if not _PAGE_CITATION_RE.search(collapsed):
            countries.update(dict.fromkeys(locality_countries(collapsed)))

        if result is not None and result.kind is TaxonNameKind.NOT_A_TAXON:
            if normalized in _SECTION_KIND_MAP:
                current_section = _SECTION_KIND_MAP[normalized]
                continue  # heading itself isn't content

        # Inline label at the start of a paragraph, e.g. "Distribution.
        # This species is known only from..." -- switch section and
        # keep only the remainder as this section's content, so the
        # label text itself doesn't pollute the stored section text.
        inline_match = _INLINE_SECTION_RE.match(collapsed)
        if inline_match:
            label = inline_match.group(1).strip().lower()
            if label in _SECTION_KIND_MAP:
                current_section = _SECTION_KIND_MAP[label]
                remainder = inline_match.group(2)
                if remainder:
                    section_texts.setdefault(current_section, []).append(remainder)
                continue

        # Unlabeled locality paragraph (monograph convention, e.g. the
        # Bechynés' 1997 Venezuelan Chrysomelidae book): after the
        # description, a paragraph opening with the all-caps country word
        # "VENEZUELA, Estado: localidad, date (collector)" with no
        # "Material examinado" label. Only reclassified out of the default
        # synonymy section, and only for the literal upper-case form, so
        # ordinary prose mentions never qualify.
        if current_section == "synonymy" and _UNLABELED_LOCALITY_RE.match(collapsed):
            section_texts.setdefault("material_examined", []).append(text)
            continue

        if current_section == "synonymy":
            country_range = closing_country_range(collapsed)
            # The same list in mixed case, naming the state. An account's
            # first paragraph stays in the synonymy zone: it is the type
            # locality. A closing range that itself names Venezuela is read
            # as distribution instead.
            if (
                not (country_range and "venezuela" in country_range.lower())
                and _STATE_LOCALITY_RE.search(collapsed)
                and not _PAGE_CITATION_RE.search(collapsed)
            ):
                first_entry = collapsed.split(";")[0]
                if is_new and collapsed.startswith("Venezuela") and re.search(
                    r"\bType\b", first_entry
                ):
                    new_type_locality = first_entry
                if section_texts:  # not the account's first paragraph
                    section_texts.setdefault("material_examined", []).append(collapsed)
                    continue
            if country_range:
                section_texts.setdefault("distribution", []).append(country_range)
                continue

        if text:
            section_texts.setdefault(current_section, []).append(text)

    synonymy_text =" ".join(section_texts.get("synonymy", []))
    if synonymy_text:
        claim.synonymy_text = synonymy_text
    material_text = " ".join(section_texts.get("material_examined", []))
    distribution_text = " ".join(section_texts.get("distribution", []))
    literature_text = " ".join(section_texts.get("literature", []))

    locality_match = _TYPE_LOCALITY_RE.search(synonymy_text)
    if locality_match:
        locality = locality_match.group(1).strip()
        claim.type_locality_text = locality
        # Country is normally "Venezuela: Region: ..." but at least one
        # real case in this corpus omits the colon ("Venezuela Bolívar:
        # ..."), so check the leading word, not an exact split-on-colon
        # token match.
        claim.described_from_venezuela = locality.strip().lower().startswith(
            "venezuela"
        )
    else:
        bare_match = _BARE_LOCALITY_RE.match(synonymy_text)
        if bare_match:
            claim.type_locality_text = bare_match.group(0).rstrip(".").strip()
            claim.described_from_venezuela = True

    if new_type_locality and not claim.described_from_venezuela:
        claim.type_locality_text = new_type_locality
        claim.described_from_venezuela = True

    if material_text:
        claim.material_examined_text = material_text
        claim.material_examined_venezuela = "venezuela" in material_text.lower()

    # Distribution prose and the type locality name countries in running text.
    countries.update(dict.fromkeys(find_countries(distribution_text)))
    countries.update(dict.fromkeys(find_countries(claim.type_locality_text or "")))
    claim.countries = list(countries)

    if distribution_text:
        claim.distribution_text = distribution_text
        claim.broad_distribution_venezuela = "venezuela" in distribution_text.lower()

    if literature_text:
        claim.literature_text = literature_text
        claim.literature_venezuela = "venezuela" in literature_text.lower()


def _surname_in(authorship: str, document_author: str) -> bool:
    """Loose check: does the species' cited author surname appear in one
    of the document's own author names? Both sides can be messy (e.g.
    "Vaz-de-Mello F.Z." vs "Vaz-de-Mello"), so this checks substring
    containment on the surname's leading token rather than exact match."""
    surname = authorship.split(",")[0].strip().split("&")[0].strip().lower()
    return bool(surname) and surname in document_author.lower()


def _build_scientific_name(result: ClassifiedName) -> str:
    # Deliberately drops result.subgenus -- the gazetteer CSV and every
    # other claim in the corpus key on the plain "Genus species" binomial,
    # not "Genus (Subgenus) species". The original text (with subgenus) is
    # still preserved in the claim's evidence.
    if result.genus and result.species and result.subspecies:
        return f"{result.genus} {result.species} {result.subspecies}"
    if result.genus and result.species:
        return f"{result.genus} {result.species}"
    if result.genus:
        return result.genus
    return result.text


def _binomial_name(result: ClassifiedName) -> str | None:
    """The "Genus species" binomial for a trinomial result -- the parent
    of a subspecies claim, per the arthropoda.net master vocabulary's own
    convention (a Subspecies row's parent_term is the species, not the
    bare genus)."""
    if result.genus and result.species:
        return f"{result.genus} {result.species}"
    return None
