"""Pull plain text out of uploaded files."""
from __future__ import annotations

import io

TEXT_EXT = {"txt", "md", "csv", "json", "log", "py", "js", "ts", "html", "css", "xml", "yml", "yaml", "sql", "ini"}


def extract_text(filename: str, data: bytes) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join((p.extract_text() or "") for p in reader.pages[:300])
    if ext == "docx":
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            parts += [" | ".join(c.text for c in r.cells) for r in t.rows]
        return "\n".join(parts)
    if ext in TEXT_EXT or not ext:
        for enc in ("utf-8", "utf-16", "cp1252"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
    raise ValueError(f"Unsupported file type: .{ext or 'unknown'}")
