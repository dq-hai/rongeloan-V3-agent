"""Local operator's ingestion CLI. No remote paths or user-supplied URLs."""
import argparse
import io
import json
from pathlib import Path
from datetime import date
from functools import lru_cache
from threading import Lock
from zipfile import ZipFile
from PIL import Image
from knowledge import Knowledge,handbook,norm

_gate=Lock()


@lru_cache(maxsize=1)
def ocr_engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)


def recognize(image):
    import numpy as np
    if image.width*image.height>10_000_000:
        raise ValueError("image exceeds 10 MP")
    with _gate:
        result,_=ocr_engine()(np.asarray(image.convert("RGB")))
    return [dict(text=t,confidence=round(float(p),4)) for _,t,p in result or []]


def blocks(path):
    suffix=path.suffix.lower()
    if path.stat().st_size>50*1024*1024:
        raise ValueError("document over 50 MiB")
    if suffix in (".xlsx",".docx"):
        with ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist())>150*1024*1024:
                raise ValueError("uncompressed document too large")
    if suffix==".pdf":
        from pypdf import PdfReader
        for i,page in enumerate(PdfReader(path).pages,1):
            text=page.extract_text() or ""
            if not text.strip():
                text="\n".join(r["text"] for pic in page.images for r in recognize(pic.image))
            yield i,text
    elif suffix==".docx":
        from docx import Document
        from docx.text.paragraph import Paragraph
        for i,block in enumerate(Document(path).iter_inner_content(),1):
            yield i,block.text if isinstance(block,Paragraph) else "\n".join(
                " | ".join(c.text for c in row.cells) for row in block.rows)
    elif suffix==".xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(path,read_only=True,data_only=True)
        try:
            for sheet in wb:
                rows=sheet.iter_rows(values_only=True)
                head=next(rows,[])
                for i,row in enumerate(rows,2):
                    yield f"{sheet.title}!{i}"," | ".join(f"{k}={v}" for k,v in zip(head,row) if v is not None)
        finally:
            wb.close()
    elif suffix in (".jpg",".jpeg",".png"):
        with Image.open(path) as image:
            yield 1,"\n".join(r["text"] for r in recognize(image))
    elif suffix==".json":
        items=json.loads(path.read_text("utf-8-sig"))
        if not isinstance(items,list): items=[items]
        for i,entry in enumerate(items,1):
            yield i,json.dumps(entry,ensure_ascii=False)
    elif suffix in (".txt",".md"):
        for i,line in enumerate(path.read_text("utf-8-sig").split("\n\n"),1):
            yield i,line
    else:
        raise ValueError("unsupported format")


def document(path,*,code,title,version,scope,start="0001-01-01",end="9999-12-31",published=True):
    if not all(isinstance(k,str) and k.strip() for k in (code,title,version,scope)):
        raise ValueError("missing document metadata")
    since,until=date.fromisoformat(start),date.fromisoformat(end)
    if since>until:raise ValueError("invalid effective dates")
    chunks=[]
    if published:
        for page,text in blocks(path):
            text=norm(text)
            while text:
                stop=min(400,len(text))
                if len(text)>400:
                    boundary=max(text.rfind(c,270,400) for c in "。！？；")
                    if boundary>=270:stop=boundary+1
                chunks.append(dict(page=page,text=text[:stop]))
                if stop==len(text):break
                text=text[stop-60:]
    return dict(code=code,title=title,scope=scope,source=path.name,version=version,published=published,
                start=since.toordinal(),end=until.toordinal(),chunks=chunks)


def from_manifest(file):
    base=file.resolve().parent
    docs=[]
    for item in json.loads(file.read_text("utf-8-sig")):
        path=(base/item.pop("file")).resolve()
        if not path.is_relative_to(base):raise ValueError("file outside manifest directory")
        docs.append(document(path,**item))
    if len({d["code"] for d in docs})!=len(docs):raise ValueError("duplicate document codes")
    return docs


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    args=cli.add_mutually_exclusive_group(required=True)
    args.add_argument("--manifest",type=Path)
    args.add_argument("--demo",action="store_true")
    options=cli.parse_args()
    db=Knowledge()
    try:print(db.index(handbook() if options.demo else from_manifest(options.manifest)))
    finally:db.close()
