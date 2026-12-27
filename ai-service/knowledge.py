"""Offline document ingestion and local or remote Qdrant search."""
import heapq
from policy_search import normalize,codes
import hashlib
import json
import os
import re
import unicodedata
import uuid
from pathlib import Path
from datetime import date
from functools import lru_cache
from threading import RLock
from qdrant_client import QdrantClient,models as q
from models import embed,rerank,ROOT,inventory,RANK


COLLECTION="rong_zh_v1"
NAMESPACE=uuid.UUID("6c5ea453-fa4f-4d18-90f5-8ad741799803")


def norm(text):
    return " ".join(unicodedata.normalize("NFKC",text).split())


def terms(text):
    text=norm(text).lower()
    return set(re.findall("[a-z0-9]+",text))|{text[i:i+2] for i in range(len(text)-1)}


def match(key,value):
    return q.FieldCondition(key=key,match=q.MatchValue(value=value))


class Knowledge:
    def __init__(self,path=None):
        self.lock=RLock()
        url=os.getenv("RONG_QDRANT_URL")
        if path is None and url:
            self.client=QdrantClient(url=url,api_key=os.getenv("RONG_QDRANT_KEY"),timeout=10)
        else:
            self.client=QdrantClient(path=str(path or os.getenv("RONG_QDRANT_DIR") or ROOT/".local/qdrant"))
        if not self.client.collection_exists(COLLECTION):
            self.client.create_collection(COLLECTION,vectors_config=q.VectorParams(size=512,distance=q.Distance.COSINE))

    def close(self):
        self.client.close()

    def scroll(self,filters):
        return list(self.iter_rows(filters))

    def iter_rows(self,filters):
        offset=None
        while True:
            rows,offset=self.client.scroll(COLLECTION,scroll_filter=filters,limit=128,offset=offset,
                                           with_payload=True,with_vectors=False)
            yield from rows
            if offset is None:return

    def index(self,documents):
        counts=dict(changed=0,unchanged=0,removed=0)
        with self.lock:
            for doc in documents:
                code=doc["code"]
                old=self.scroll(q.Filter(must=[match("code",code)]))
                if not doc.get("published",True):
                    if old:self.client.delete(COLLECTION,[p.id for p in old],wait=True)
                    counts["removed"]+=len(old)
                    continue
                chunks=doc["chunks"]
                if not chunks:raise ValueError("No content: "+code)
                digest=hashlib.sha256(json.dumps(doc,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                if len(old)==len(chunks) and all(p.payload["digest"]==digest for p in old):
                    counts["unchanged"]+=len(old)
                    continue
                rows=[]
                for i,c in enumerate(chunks):
                    body={k:v for k,v in doc.items() if k!="chunks"}
                    body.update(c,chunk=i,digest=digest)
                    rows.append(body)
                ids=[str(uuid.uuid5(NAMESPACE,code+"#"+str(i))) for i in range(len(rows))]
                points=[]
                for start in range(0,len(rows),16):
                    group=rows[start:start+16]
                    vectors=embed([r["title"]+" "+r.get("tags","")+" "+r["text"] for r in group])
                    points.extend(q.PointStruct(id=ids[start+i],vector=v,payload=group[i]) for i,v in enumerate(vectors))
                self.client.upsert(COLLECTION,points=points,wait=True)
                remaining=[p.id for p in old if p.id not in ids]
                if remaining:self.client.delete(COLLECTION,remaining,wait=True)
                counts["changed"]+=len(rows)
                counts["removed"]+=len(remaining)
        return counts

    def search(self,question,scopes,top=3,reranking=True,asof=None):
        if not scopes or not question.strip():return []
        ids=codes(question)
        question=normalize(question)
        day=(asof or date.today()).toordinal()
        filters=q.Filter(must=[
            q.FieldCondition(key="scope",match=q.MatchAny(any=list(scopes))),
            q.FieldCondition(key="start",range=q.Range(lte=day)),
            q.FieldCondition(key="end",range=q.Range(gte=day))])
        if ids:
            filters.must.append(q.FieldCondition(key="code",match=q.MatchAny(any=ids)))
            with self.lock:
                rows=heapq.nsmallest(top,self.iter_rows(filters),key=lambda p:(ids.index(p.payload["code"]),p.payload["chunk"]))
            return [{**p.payload,"score":1.0,"reranked":False} for p in rows]
        try:
            vector=embed(["为这个句子生成表示以用于检索相关文章："+question])[0]
        except (ImportError,RuntimeError,OSError,ValueError):
            vector=None
        tokens=terms(question)
        def lex(p):
            d=p.payload
            return len(tokens & terms(d["text"]))+3*len(tokens & terms(d["title"]+" "+d.get("tags","")))
        with self.lock:
            semantic=[] if vector is None else self.client.query_points(COLLECTION,query=vector,query_filter=filters,limit=20).points
            candidates=((lex(p),p) for p in self.iter_rows(filters))
            lexical=[p for weight,p in heapq.nlargest(20,candidates,key=lambda item:item[0]) if weight]
        def keyword_only():
            return [{**p.payload,"score":lex(p),"reranked":False,"keyword_only":True}
                    for p in lexical if lex(p)>=3][:top]
        if vector is None:return keyword_only()
        score={}
        lookup={}
        cosine={p.id:float(p.score) for p in semantic}
        for ranking in (semantic,lexical):
            for i,p in enumerate(ranking):
                score[p.id]=score.get(p.id,0)+1/(60+i)
                lookup[p.id]=p
        keys=sorted(score,key=score.get,reverse=True)[:10]
        if not keys:return []
        ranked=reranking and inventory()[RANK]["present"]
        if ranked:
            try:
                values=rerank(question,[lookup[k].payload["title"]+" "+lookup[k].payload["text"] for k in keys])
            except (ImportError,RuntimeError,OSError,ValueError):
                return keyword_only()
            order=sorted(zip(keys,values),key=lambda x:x[1],reverse=True)
        else:
            order=[(k,cosine.get(k,0)) for k in keys]
        output=[]
        for k,confidence in order:
            p=lookup[k]
            if confidence<(.01 if ranked else .65):continue
            if cosine.get(k,0)<.45 and not lex(p):continue
            output.append({**p.payload,"score":round(confidence,6),"reranked":ranked})
            if len(output)>=top:break
        return output


@lru_cache(maxsize=1)
def knowledge():
    return Knowledge()


def handbook():
    raw=ROOT/"v3/knowledge/handbook.json"
    return [dict(code=row["id"],title=row["title"],tags=row["tags"],scope="demo",version="1",
                 source=raw.name,start=1,end=date.max.toordinal(),chunks=[dict(text=row["text"],page=i)])
            for i,row in enumerate(json.loads(raw.read_text("utf8")),1)]
