"""Page-local character windows preserve Japanese text without word splitting."""

import hashlib
from .. import store as s
from io import BytesIO

import numpy as np
from .. import local_ai
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from ..models import ROOT, load_config


def chunks(reader, filename, size=550, overlap=80):
    if not 0 <= overlap < size:
        raise ValueError("Require 0 <= overlap < size")
    for page, item in enumerate(reader.pages, 1):
        text = (item.extract_text() or "").strip()
        for start in range(0, len(text), size - overlap):
            yield dict(file=filename, page=page, text=text[start : start + size])
            if start + size >= len(text):
                break


def embed(texts):
    return local_ai.client().embed(model="bge-m3", input=texts).embeddings


def retrieve(query, docs=None, cache=None, embedder=embed, top_k=None, threshold=None):
    config = load_config()
    threshold = config["rag_threshold"]["value"] if threshold is None else threshold
    top_k = config["rag_top_k"]["value"] if top_k is None else top_k
    docs = docs or ROOT / "data/docs"
    files = sorted(docs.glob("*.pdf"))
    if not files:
        return {"status": "No PDFs in data/docs/", "chunks": []}
    candidates, skipped = [], []
    with s.transaction(cache) as conn:
        for path in files:
            raw = path.read_bytes()
            version = "bge-m3-window550-80:" + hashlib.sha256(raw).hexdigest()
            cols = s.chunks.c
            rows = conn.execute(
                s.sa.select(cols.page, cols.text, cols.vector)
                .where(cols.file == path.name, cols.version == version)
                .order_by(cols.id)
            ).fetchall()
            if not rows:
                try:
                    pieces = list(chunks(PdfReader(BytesIO(raw)), path.name))
                except (PdfReadError, ValueError, KeyError):
                    pieces = []
                if not pieces:
                    skipped.append(path.name)
                    continue
                for start in range(0, len(pieces), 32):
                    batch = pieces[start : start + 32]
                    for piece, vec in zip(
                        batch, embedder([p["text"] for p in batch]), strict=True
                    ):
                        rows.append(
                            (
                                piece["page"],
                                piece["text"],
                                np.asarray(vec, dtype="<f4").tobytes(),
                            )
                        )
                conn.execute(s.chunks.delete().where(cols.file == path.name))
                conn.execute(
                    s.chunks.insert(),
                    [
                        dict(
                            file=path.name,
                            version=version,
                            page=page,
                            text=text,
                            vector=vec,
                        )
                        for page, text, vec in rows
                    ],
                )
            candidates.extend((path.name, *r) for r in rows)
    if not candidates:
        return {
            "status": "No extractable document text",
            "chunks": [],
            "skipped": skipped,
        }
    q = np.array(embedder([query])[0])
    matches = []
    for filename, page, text, blob in candidates:
        v = np.frombuffer(blob, dtype="<f4")
        norm = np.linalg.norm(q) * np.linalg.norm(v)
        score = float(q @ v / norm) if norm else 0.0
        if score >= threshold:
            matches.append(dict(file=filename, page=page, text=text, score=score))
    matches.sort(key=lambda r: -r["score"])
    return {"status": "ok", "chunks": matches[:top_k], "skipped": skipped}


def search_documents(query: str):
    """Retrieve methodology excerpts with PDF filenames and page numbers."""
    return retrieve(query)
