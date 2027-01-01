"""Local engineering evidence search; no model, network or live system required."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import rag

MAX_BYTES = 30_000_000
MAX_PAGES = 400

def load_rows(path):
    path = Path(path)
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("index too large")
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) > 10_000:
        raise ValueError("invalid index")
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"brand","model","doc_type","source","page","text","sha256"} or not {"brand","model","doc_type","source","page","text"} <= row.keys():
            raise ValueError("invalid evidence fields")
        rag.metadata(row["brand"], row["model"], row["doc_type"])
        if not isinstance(row["text"], str) or not 1 <= len(row["text"]) <= 30_000:
            raise ValueError("invalid evidence")
        if not isinstance(row["source"], str) or not 1 <= len(row["source"]) <= 240 or any(ord(c) < 32 for c in row["source"]):
            raise ValueError("source required")
        if type(row["page"]) is not int or row["page"] < 1:
            raise ValueError("page required")
        if "sha256" in row and (not isinstance(row["sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])):
            raise ValueError("invalid source SHA-256")
    return rows

def lookup(rows, brand, model, query, doc_type="manual"):
    """Fail closed on mismatched models, manufacturers, part codes and document type."""
    rag.metadata(brand, model, doc_type)
    if not isinstance(query, str) or not 1 <= len(query) <= 3000 or not query.strip():
        raise ValueError("invalid query")
    canonical = lambda name: rag.BRANDS.get(rag.norm(name), name)
    brand_key = rag.norm(canonical(brand))
    # Normalize known brand aliases or preserve the operator's explicit unknown brand.
    candidates = [r for r in rows if rag.norm(canonical(r["brand"])) == brand_key
                  and rag.norm(r["model"]) == rag.norm(model)]
    if not candidates:
        return []
    exact_brand = canonical(candidates[0]["brand"])
    # Preserve page and provenance, and only expose a bounded evidence excerpt.
    hits = rag.rank([dict(r, brand=exact_brand) for r in candidates],
                    query, doc_type, brand=exact_brand, model=model)
    return [{"brand":r["brand"], "model":r["model"], "doc_type":r["doc_type"],
             "source":r["source"], "page":r["page"], "sha256":r.get("sha256"),
             "excerpt":r["text"][:1500], "score":round(r["score"], 5)} for r in hits]

def page_selection(spec, page_count):
    """Only operator-reviewed, explicitly selected pages may be attributed."""
    if not isinstance(spec, str) or not 1 <= len(spec) <= 2000:
        raise ValueError("reviewed page ranges required")
    result = set()
    for item in spec.split(","):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", item.strip())
        if not m:
            raise ValueError("invalid page range")
        first, last = int(m[1]), int(m[2] or m[1])
        if not 1 <= first <= last <= page_count:
            raise ValueError("page range outside document")
        for page in range(first, last + 1):
            if page in result:
                raise ValueError("duplicate page")
            result.add(page)
    return sorted(result)


def index_pdf(pdf_path, output, brand, model, doc_type, expected_sha256, pages=None):
    """Bind the exact reviewed PDF bytes and operator-selected model pages."""
    from pypdf import PdfReader
    rag.metadata(brand, model, doc_type)
    pdf_path, output = Path(pdf_path), Path(output)
    if pdf_path.resolve() == output.resolve():
        raise ValueError("invalid PDF or output")
    with pdf_path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("PDF too large")
    digest = hashlib.sha256(raw).hexdigest()
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256) or digest != expected_sha256:
        raise ValueError("source hash mismatch")
    pdf = PdfReader(io.BytesIO(raw))
    if pdf.is_encrypted or len(pdf.pages) > MAX_PAGES:
        raise ValueError("encrypted or oversized PDF")
    model_key = rag.norm(model)
    prefix_match = re.match(r"^([^0-9]+)\d", model_key)
    prefix = prefix_match[1] if prefix_match else None
    rows = []
    for page_num in page_selection(pages, len(pdf.pages)):
        txt = " ".join((pdf.pages[page_num - 1].extract_text() or "").split())[:30000]
        tokens = set(rag.words(txt))
        # Conservative first release: reject unlabeled and ambiguous family pages.
        # A reviewed continuation page without an explicit model is not indexed.
        if model_key not in tokens:
            raise ValueError(f"page {page_num}: exact model label missing")
        if prefix and any(t != model_key and t.startswith(prefix) and t[len(prefix):len(prefix)+1].isdigit() for t in tokens):
            raise ValueError(f"page {page_num}: possible other model variant")
        if rag.brands(txt) - {rag.BRANDS.get(rag.norm(brand), brand)}:
            raise ValueError(f"page {page_num}: conflicting brand")
        rows.append(dict(rag.metadata(brand, model, doc_type), source=pdf_path.name,
                         page=page_num, text=txt, sha256=digest))
    encoded = json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ValueError("index too large")
    # Exclusive creation; never overwrite another private index.
    with output.open("xb") as f:
        f.write(encoded)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    search = sub.add_parser("search")
    search.add_argument("index"); search.add_argument("brand"); search.add_argument("model")
    search.add_argument("query"); search.add_argument("--type", default="manual", choices=rag.TYPES)
    index = sub.add_parser("index-pdf")
    for name in ("pdf","output","brand","model","type","sha256"):
        index.add_argument(name)
    index.add_argument("--pages", required=True, help="reviewed model pages, e.g. 1,3-5")
    a = parser.parse_args()
    if a.action == "search":
        print(json.dumps(lookup(load_rows(a.index), a.brand, a.model, a.query, a.type), ensure_ascii=False, indent=2))
    else:
        print(index_pdf(a.pdf, a.output, a.brand, a.model, a.type, a.sha256, a.pages))
if __name__ == "__main__":
    main()
