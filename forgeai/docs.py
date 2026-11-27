"""Load a document folder (txt, md, pdf, csv) and split it into chunks."""
import csv, pathlib
from dataclasses import dataclass


@dataclass
class Doc:
    name: str
    path: str
    kind: str      # text | pdf | csv
    text: str


@dataclass
class Chunk:
    id: str
    doc: str
    text: str


def _pdf(p):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit("PDF support needs: pip install pypdf")
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)


def _csv_text(p):
    with open(p, newline="", encoding="utf-8", errors="ignore") as f:
        return "\n".join(" | ".join(f"{k}: {v}" for k, v in row.items()) for row in csv.DictReader(f))


def load_folder(folder):
    docs = []
    for p in sorted(pathlib.Path(folder).rglob("*")):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext in (".txt", ".md"):
            text, kind = p.read_text(encoding="utf-8", errors="ignore"), "text"
        elif ext == ".pdf":
            text, kind = _pdf(p), "pdf"
        elif ext == ".csv":
            text, kind = _csv_text(p), "csv"
        else:
            continue
        if text.strip():
            docs.append(Doc(p.name, str(p), kind, text))
    if not docs:
        raise SystemExit(f"No readable documents in {folder}")
    return docs


def chunk_docs(docs, size=150, overlap=30):
    chunks = []
    for d in docs:
        if d.kind == "csv":                       # one row = one chunk
            for i, line in enumerate(d.text.splitlines()):
                chunks.append(Chunk(f"{d.name}#{i}", d.name, line))
            continue
        words, step, i, n = d.text.split(), max(1, size - overlap), 0, 0
        while i < len(words):
            chunks.append(Chunk(f"{d.name}#{n}", d.name, " ".join(words[i:i + size])))
            n += 1
            if i + size >= len(words):
                break
            i += step
    return chunks
