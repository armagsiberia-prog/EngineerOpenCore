# EngineerOpenCore

A local-first engineering evidence retrieval tool extracted from a field service engineer's private automation workflow. The first release isolates exact-model document retrieval and a read-only Model Context Protocol (MCP) interface. It does not publish articles, send messages, operate machinery or make repair decisions.

## Why
A service engineer needs references for the actual equipment variant, not plausible content about a neighboring model. The search applies mandatory manufacturer, exact model, document type, and explicit numeric identifier constraints before lexical BM25/trigram ranking. No LLM is needed for evidence retrieval. An empty result means no matching evidence was located; do not make up the missing specification.

## Quickstart (Python 3.12)
```sh
python -m venv .venv
# Activate your environment, then:
pip install -r requirements.txt
# Windows/Python 3.12 reproducible tested resolution: requirements-windows-py312.lock
python core.py search examples/demo.json DemoWorks DW-100 "pump AB-123"
python test_core.py
python server.py --index examples/demo.json
```
The sample dataset is fictional, solely for testing. All returned references in it are invented test fixtures. For your own legally obtained PDF, compute its SHA-256 locally and use:
```sh
python core.py index-pdf manual.pdf private-index.json BRAND MODEL manual SHA256 --pages 1,3-5
```
The operator must verify document rights, edition and exact page-level equipment scope before indexing. The SHA is computed over the same bytes actually parsed, and --pages is mandatory. The conservative first release rejects a selected page without an exact model label or with an apparent competing family model code. This deliberately sacrifices recall: unlabelled continuation pages and some ambiguous technical pages cannot be imported yet. It does not infer a model from a document title or guarantee semantic completeness. Text-bearing PDFs only; OCR is not yet incorporated. Document contents aren't bundled; store personal indexes under a separate private folder.

## MCP integration
Launch `server.py --index <your-local-index>` via your MCP client using Python from the virtual environment and stdio transport. The single tool is `knowledge.lookup`, with required string fields `brand`, `model`, `query`, plus optional `doc_type` (manual, parts, datasheet, catalog, repair_report). Returns up to five source/page excerpts and a found/not_found status. No paths, downloads, shell commands or mutation are exposed as MCP tool inputs. Give access only to trusted local MCP clients.

## Status
This is a deliberately small, independent first slice of a larger private prototype developed with Codex. Current retrieval is lexical; optical nameplate and voice extraction, automatic model inference, semantic reranking, and publishing are not included. English and Russian basic equipment terms are supported; not a comprehensive multilingual terminology database. Search recall depends on quality of source text and metadata; human verification remains essential. Contributions, issue reports based on fictional examples and new tests are welcome.

## Privacy
No telemetry, credentials, private customer files or model weights. Document text can be sensitive; results are returned to the calling MCP client, so prefer a trusted local client and do not send confidential results externally without permission. The public package intentionally excludes the live site's content, private workflows and production history.

## License
Released under the MIT license. See LICENSE and NOTICE.md for source and dependency metadata. No third-party code or document corpus is bundled.
