from docling.document_converter import DocumentConverter

converter = DocumentConverter()
result = converter.convert("data/input/2677-Article_Text-11743-1-10-20241010.pdf")

with open("data/md/scarabaeidae_docling.md", "w", encoding="utf-8") as f:
    f.write(result.document.export_to_markdown())

print("Done.")