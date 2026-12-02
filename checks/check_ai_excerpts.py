"""Public review checks, synthetic input only. No API calls or model downloads."""
import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]

def load(path, names):
    tree=ast.parse((ROOT/path).read_text(encoding="utf-8"))
    chosen=[]
    for n in tree.body:
        name=getattr(n,"name",None)
        if isinstance(n,ast.Assign):
            name=getattr(n.targets[0],"id",None)
        if name in names:
            chosen.append(n)
    scope={"dataclass":dataclass,"Any":Any,"re":re}
    exec(compile(ast.Module(body=chosen,type_ignores=[]),str(path),"exec"),scope)
    return scope

card=load("excerpts/book_card/builder_excerpt.py",{
    "_Source","Statement","_Claim","_DIGITS","_SINGLE_FIELDS",
    "digits_supported","_claims_from","_statements_from","_line_context","_CONTEXT_BEFORE"})
card["PLOT_PARTS"]=("앞부분","중간","뒷부분","결말")
S=card["_Source"]
Statement=card["Statement"]
assert card["digits_supported"](Statement("42",(S("https://example.test","synthetic","42"),)))
assert not card["digits_supported"](Statement("43",(S("https://example.test","synthetic","42"),)))
kept,dropped=card["_claims_from"]({"intro":{"text":"synthetic","evidence":[True,-1,9]},"setting":{"text":"synthetic","evidence":[0,0]}},1)
assert dropped==1 and len(kept)==1 and kept[0].evidence==(0,)
blocks=[SimpleNamespace(type="text",text="no source",citations=[])]
assert card["_statements_from"](blocks)==[]
blocks=[SimpleNamespace(type="text",text="synthetic",citations=[SimpleNamespace(url="https://example.test",title="test",cited_text="synthetic")])]
assert len(card["_statements_from"](blocks))==1
rag=load("excerpts/book_text/retriever.py",{"ENDING","ENDING_QUESTIONS","PassageNode","position_of"})
n=rag["PassageNode"](0,"synthetic passage","앞부분",None,("synthetic question",))
assert "synthetic question" in n.embed_text() and n.text=="synthetic passage"
end=rag["PassageNode"](1,"synthetic ending",rag["ENDING"],None,())
assert end.index_questions()==rag["ENDING_QUESTIONS"]
assert [rag["position_of"](i,9) for i in (0,3,6)]==["앞부분","중간","뒷부분"]
print("8 synthetic behavior checks passed; no model/API/integration execution")
