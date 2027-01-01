import asyncio
import json
from pathlib import Path
import sys
import tempfile
import hashlib
from core import load_rows, lookup, index_pdf, page_selection

ROOT = Path(__file__).resolve().parent
ROWS = load_rows(ROOT / "examples" / "demo.json")
def search(brand="DemoWorks", model="DW-100", query="pump AB-123", doc_type="manual"):
    return lookup(ROWS, brand, model, query, doc_type)
assert len(search()) == 1
assert search()[0]["page"] == 1
assert not search(model="DW-10")
assert not search(query="pump AB-12")
assert not search(query="pump AB-1234")
assert not search(query="valve")
assert not search(query="LG pump AB-123")
assert not search(brand="LG", query="pump AB-123")
assert search(doc_type="parts")[0]["page"] == 3
assert search(model="DW-1000", query="pump AB-1234")[0]["page"] == 2
for args in ({"model":"../bad"}, {"query":""}, {"doc_type":"unknown"}):
    try:
        search(**args)
    except ValueError:
        pass
    else:
        raise AssertionError(args)

async def mcp_test():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params=StdioServerParameters(command=sys.executable,args=["-B",str(ROOT/"server.py"),"--index",str(ROOT/"examples"/"demo.json")])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await asyncio.wait_for(session.initialize(),10)
            assert [tool.name for tool in (await asyncio.wait_for(session.list_tools(),10)).tools] == ["knowledge.lookup"]
            good=await asyncio.wait_for(session.call_tool("knowledge.lookup",{"brand":"DemoWorks","model":"DW-100","query":"pump AB-123"}),10)
            assert not good.isError
            result=json.loads(good.content[0].text)
            assert result["rows"]==search()
            bad=await asyncio.wait_for(session.call_tool("knowledge.lookup",{"brand":"DemoWorks","model":"DW-10","query":"pump"}),10)
            assert json.loads(bad.content[0].text)["status"]=="not_found"
            invalid=await asyncio.wait_for(session.call_tool("knowledge.lookup",{"brand":"DemoWorks","model":"../bad","query":"pump"}),10)
            assert invalid.isError
            denied=await asyncio.wait_for(session.call_tool("knowledge.write",{}),10)
            assert denied.isError
asyncio.run(mcp_test())

# A mismatched SHA must fail before attempting to open a PDF.
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"source.pdf"; path.write_bytes(b"synthetic non-PDF test")
    try:
        index_pdf(path,Path(tmp)/"out.json","DemoWorks","DW-100","manual","0"*64)
    except ValueError as exc:
        assert "hash mismatch" in str(exc)
    else:
        raise AssertionError("incorrect hash accepted")
# Generate a small fictional multi-model PDF without external content.
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
def sample_pdf(path):
    w = PdfWriter()
    font = w._add_object(DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")}))
    for text in ("DW-100 pump AB-123 synthetic documentation.", "DW-1000 pump AB-1234.", "DW-100 DW-1000 joint page.", "Unlabelled pump AB-123.", "DW-100 LG pump AB-123."):
        p=w.add_blank_page(width=400,height=200)
        p[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
        st=DecodedStreamObject();st.set_data(("BT /F1 14 Tf 20 100 Td ("+text+") Tj ET").encode("ascii"))
        p[NameObject("/Contents")]=w._add_object(st)
    w.write(path)

def reject(fn):
    try:fn()
    except (ValueError, FileExistsError, TypeError):pass
    else:raise AssertionError("invalid input accepted")

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"synthetic.pdf"
    out=Path(tmp)/"out.json"
    sample_pdf(path)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    assert index_pdf(path,out,"DemoWorks","DW-100","manual",digest,"1")==1
    rows=load_rows(out);hits=lookup(rows,"DemoWorks","DW-100","pump AB-123")
    assert len(hits)==1 and hits[0]["page"]==1 and hits[0]["sha256"]==digest
    assert not lookup(rows,"DemoWorks","DW-1000","pump AB-1234")
    assert not lookup(rows,"DemoWorks","DW-100","pump AB-1234")
    original=out.read_bytes()
    reject(lambda:index_pdf(path,out,"DemoWorks","DW-100","manual",digest,"1"))
    assert out.read_bytes()==original
    for pages in (None,"2","1-2","3","4","5","0","6","1,1","2-1","../1"):
        candidate=Path(tmp)/"rejected.json"
        reject(lambda:index_pdf(path,candidate,"DemoWorks","DW-100","manual",digest,pages))
        assert not candidate.exists()
    assert page_selection("1,3-5",5)==[1,3,4,5]
    second=Path(tmp)/"second.json"
    assert index_pdf(path,second,"DemoWorks","DW-1000","manual",digest,"2")==1
    assert lookup(load_rows(second),"DemoWorks","DW-1000","pump AB-1234")[0]["page"]==2
    for data in ([{"brand":"DemoWorks","model":"DW-100","doc_type":"manual","source":"demo","page":1,"text":"fixture","sha256":"bad"}], [{"brand":"DemoWorks","model":"DW-100","doc_type":"manual","source":"demo","page":1,"text":"fixture","private_extra":"no"}]):
        candidate=Path(tmp)/"bad.json";candidate.write_text(json.dumps(data),encoding="utf-8")
        reject(lambda:load_rows(candidate))
    # Brand alias is canonicalized, without overriding an explicit conflicting brand.
    assert lookup(ROWS,"лджи","DW-100","valve XX-900")[0]["brand"]=="LG"

print("OK: exact model/part/brand assertions; real MCP stdio; hash and explicit page import; 11 invalid scopes rejected; no overwritten index")
