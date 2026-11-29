from __future__ import annotations

from sherborn.taxonomy.countries import find_countries, locality_countries


def test_clean_english_list_with_trailing_and():
    # Real corpus text (Agamopus lampros, data/output/*_venezuela_claims.csv).
    text = "Mexico, Guatemala, El Salvador, Nicaragua, Costa Rica, Panama, Colombia and Venezuela."

    assert find_countries(text) == [
        "Mexico",
        "Guatemala",
        "El Salvador",
        "Nicaragua",
        "Costa Rica",
        "Panama",
        "Colombia",
        "Venezuela",
    ]


def test_spanish_list_with_accents_and_y_conjunction():
    # Real corpus text: accented "Panamá"/"Brasil", Spanish "y" instead of
    # "and", plus trailing prose the scan must ignore rather than choke on.
    text = (
        "Belice, Guatemala, Nicaragua, Costa Rica, Panamá Colombia, Venezuela, "
        "Guyana, Brasil y Ecuador; distribución altitudinal: 0-1700 m snm."
    )

    assert find_countries(text) == [
        "Belize",
        "Guatemala",
        "Nicaragua",
        "Costa Rica",
        "Panama",
        "Colombia",
        "Venezuela",
        "Guyana",
        "Brasil",
        "Ecuador",
    ]


def test_multiword_alias_not_split_into_bare_guyana():
    # "Guyana Francesa" must resolve to French Guiana whole, not leave a
    # dangling bare "Guyana" match behind.
    text = "Trinidad, Colombia, Venezuela, Surinam, Guyana Francesa, Brasil, Peru y Bolivia."

    countries = find_countries(text)

    assert "French Guiana" in countries
    assert countries.count("Guyana") == 0


def test_trinidad_and_tobago_kept_whole_despite_and():
    text = "Venezuela, Trinidad and Tobago, and Guyana (Canhedo 2006)."

    assert find_countries(text) == ["Venezuela", "Trinidad and Tobago", "Guyana"]


def test_deduplicates_repeated_mentions():
    text = "Venezuela and Brazil (Canhedo 2006, CEMT). Also found in Venezuela."

    assert find_countries(text) == ["Venezuela", "Brasil"]


def test_avoids_substring_false_positive():
    # "Cuba" is a literal substring of "incubado" -- word-boundary
    # anchoring must not let that count as a Cuba mention.
    assert find_countries("Fue incubado en laboratorio.") == []


def test_returns_empty_for_unparseable_prose():
    assert find_countries("Only known from the type locality.") == []


def test_returns_empty_for_empty_text():
    assert find_countries("") == []


def test_german_names_and_old_guiana_abbreviations():
    assert find_countries("Br. Guiana. - Surinam. - Fr. Guyana. Kolumbien. Brasilien") == [
        "Guyana", "Suriname", "French Guiana", "Colombia", "Brasil",
    ]


def test_locality_paragraph_ignores_collection_addresses_and_prose():
    text = (
        "Brasilien, Amapa: Serra do Navio (J. et B. Bechyne, Mus. Goeldi); "
        "Obidos (coll. Venezuela Society). Es ist aus Panama bekannt."
    )

    assert locality_countries(text) == ["Brasil"]
    assert locality_countries("Diese Art lebt in Bolivien und Peru.") == []


def test_locality_paragraph_reads_each_entry():
    assert locality_countries("Peru: Pachitea (Mus. Stockholm). Ecuador: Quito.") == [
        "Peru", "Ecuador",
    ]
    assert locality_countries("COLOMBIA, PANAM\u00c1, TRINIDAD, GUYANA.") == [
        "Colombia", "Panama", "Trinidad and Tobago", "Guyana",
    ]
