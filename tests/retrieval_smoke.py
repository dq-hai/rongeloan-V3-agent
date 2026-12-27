import time,json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from knowledge import Knowledge,handbook,ROOT

examples=json.loads((ROOT/"tests/retrieval_examples.json").read_text("utf8"))
with TemporaryDirectory(dir=ROOT/".local") as tmp:
    db=Knowledge(tmp)
    docs=handbook()
    db.index(docs+[{**docs[0],"code":"EXPIRED","end":date(2020,1,1).toordinal()},
                   {**docs[0],"code":"PRIVATE","scope":"admin"}])
    assert not db.search("复核",["public"])
    assert db.search("制度 ops－01 原文",["demo"])[0]["code"]=="OPS-01"
    assert not db.search("OPS-01",["employee"])
    assert not db.search("OPS-99 经营流水",["demo"])
    from unittest.mock import patch
    with patch('knowledge.embed',side_effect=OSError()):
        assert db.search("补件",["demo"])[0]["keyword_only"]
        assert db.search("OPS-01",["demo"])[0]["code"]=="OPS-01"
    db.search("业务",["demo"])
    result=[]
    for use in (False,True):
        for question,expected in examples:
            t=time.perf_counter()
            rows=db.search(question,["demo"],reranking=use)
            ids=[r["code"] for r in rows]
            result.append(dict(query=question,reranking=use,expected=expected,actual=ids,ms=round(1000*(time.perf_counter()-t),1)))
            assert not {"EXPIRED","PRIVATE"} & set(ids)
            assert all(r["source"] and r["version"] and r["page"] and r["text"] for r in rows)
    assert not db.search("明天火星天气怎样",["demo"])
    print(json.dumps(result,ensure_ascii=False))
    assert all(r["expected"] in r["actual"] for r in result if r["reranking"])
    db.index([{**docs[0],"published":False}])
    assert docs[0]["code"] not in [v["code"] for v in db.search(examples[0][0],["demo"])]
    assert not db.search("OPS-01",["demo"])
    print("Exact references, authorization, offline keywords, withdrawal OK")
    db.close()
