from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from sherborn.document.markdown import MarkdownBuilder
from sherborn.document.models import (
    BulletList,
    Citation,
    Figure,
    Heading,
    NumberedList,
    Paragraph,
    Reference,
    Table,
)


def print_header(title: str) -> None:
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def summarize(document) -> None:
    counts = Counter(type(node).__name__ for node in document.nodes)

    print_header("DOCUMENT")
    print(f"ID          : {document.id}")
    print(f"Filename    : {document.source.filename}")
    print(f"Local path  : {document.source.local_path}")
    print(f"Repository  : {document.source.repository}")
    print(f"URL         : {document.source.url}")
    print()
    print("Metadata")
    print(f"  Title     : {document.metadata.title}")
    print(f"  Authors   : {', '.join(document.metadata.authors)}")
    print(f"  Year      : {document.metadata.year}")
    print(f"  Journal   : {document.metadata.journal}")
    print(f"  DOI       : {document.metadata.doi}")
    print()
    print("Node summary")
    print(f"  Total nodes : {len(document.nodes)}")
    for name, count in sorted(counts.items()):
        print(f"  {name:<15} {count}")


def inspect_nodes(document) -> None:
    print_header("NODES")
    for index, node in enumerate(document.nodes, start=1):
        print(f"[{index:03}] {type(node).__name__}")
        if isinstance(node, Heading):
            print(f"      Level : {node.level}")
            print(f"      Text  : {node.text}")
        elif isinstance(node, Paragraph):
            text = node.text.replace("\n", " ")
            if len(text) > 120:
                text = text[:120] + "..."
            print(f"      {text}")
        elif isinstance(node, BulletList):
            print(f"      Items : {len(node.items)}")
            for item in node.items:
                print(f"        - {item}")
        elif isinstance(node, NumberedList):
            print(f"      Items : {len(node.items)}")
            for item in node.items:
                print(f"        {item}")
        elif isinstance(node, Table):
            print(f"      Rows : {len(node.rows)}")
        elif isinstance(node, Figure):
            print(f"      Caption : {node.caption}")
        elif isinstance(node, Citation):
            print(f"      {node.text}")
        elif isinstance(node, Reference):
            print(f"      {node.text}")
        print()


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage:")
        print("    python scripts/inspect_document.py <markdown_file>")
        sys.exit(1)

    filename = Path(sys.argv[1])
    if not filename.exists():
        print(f"File not found: {filename}")
        sys.exit(1)

    builder = MarkdownBuilder()
    document = builder.build(filename)

    summarize(document)
    inspect_nodes(document)


if __name__ == "__main__":
    main()
