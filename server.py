"""Read-only local MCP server. Index path is set by the operator at startup."""
import argparse
from mcp.server.fastmcp import FastMCP
from core import load_rows, lookup

def make_server(rows):
    server = FastMCP("EngineerOpenCore", log_level="ERROR")

    @server.tool(name="knowledge.lookup")
    def knowledge_lookup(brand: str, model: str, query: str, doc_type: str = "manual") -> dict:
        """Return verified source excerpts for the exact equipment scope; no diagnosis."""
        hits = lookup(rows, brand, model, query, doc_type)
        return {"version": "1", "status": "found" if hits else "not_found", "rows": hits}

    return server

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", required=True)
    args = parser.parse_args()
    make_server(load_rows(args.index)).run(transport="stdio")
