import os
import secrets
from fastapi import FastAPI,Request,HTTPException,Depends
from fastapi.middleware.trustedhost import TrustedHostMiddleware
import models

app=FastAPI(title="融e贷 AI 服务",docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver"])

def internal(request:Request):
    expected=os.getenv("RONG_AI_KEY","")
    if len(expected)<32 or not secrets.compare_digest(expected.encode(),request.headers.get("X-Service-Key","").encode()):
        raise HTTPException(403,"仅允许经过认证的业务服务访问")

@app.get("/health")
def health():
    return {"status":"ok","models":models.inventory()}

@app.post("/internal/check",dependencies=[Depends(internal)])
def probe():
    vector=models.embed(["模型运行检查"])[0]
    return {"dimensions":len(vector),"models":models.inventory()}

from workflows import Question,ask
from documents import recognize
from PIL import Image
import io
import httpx
from fastapi import Body
from urllib.parse import urlparse


@app.post("/internal/ask",dependencies=[Depends(internal)])
def agent(q:Question,request:Request):
    base=os.getenv("RONG_API_URL","http://127.0.0.1:8080/api/v3").rstrip("/")
    url=urlparse(base)
    if url.scheme!="https" and not (url.scheme=="http" and url.hostname in ("127.0.0.1","localhost")):
        raise HTTPException(503,"后端地址配置无效")
    bearer=request.headers.get("Authorization","")
    if not bearer.startswith("Bearer "):raise HTTPException(401,"需要登录")
    with httpx.Client(timeout=5,trust_env=False,follow_redirects=False,headers={"Authorization":bearer}) as client:
        def fetch(path):
            for attempt in range(2):
                try:
                    res=client.get(base+"/"+path)
                    break
                except (httpx.TimeoutException,httpx.ConnectError):
                    if attempt:raise TimeoutError("查询后端超时")
            if res.status_code!=200:
                status=res.status_code if res.status_code in (401,403,404,429) else 503
                if status==503:raise OSError("查询暂不可用")
                raise HTTPException(status,"无法读取业务记录")
            return res.json()
        # Share one immutable case snapshot across this request's parallel tool reads.
        from threading import Lock
        lock=Lock()
        snapshot={}
        def get(path):
            if path!="identity/me" and not path.startswith("cases/"):return fetch(path)
            with lock:
                if path not in snapshot:snapshot[path]=fetch(path)
                return snapshot[path]
        def attachment(customer,record):
            from uuid import UUID
            import hashlib
            url=base+"/customers/"+str(int(customer))+"/materials/"+str(UUID(record["id"]))
            res=client.get(url)
            if res.status_code in (401,403):raise HTTPException(res.status_code,"无权限读取附件")
            if res.status_code!=200 or hashlib.sha256(res.content).hexdigest()!=record["sha256"]:
                raise ValueError("附件不可用或摘要不符")
            return res.content
        get.attachment=attachment
        try:
            me=get("identity/me")
            return ask(q,get,["employee","department-"+str(me["departmentId"])])
        except ValueError as e:
            raise HTTPException(422,"请检查问题和申请编号") from e
        except (OSError,httpx.HTTPError) as e:
            raise HTTPException(503,"无法读取业务数据") from e


@app.post("/internal/ocr",dependencies=[Depends(internal)])
def image_ocr(raw:bytes=Body(media_type="application/octet-stream")):
    if len(raw)>5*1024*1024:raise HTTPException(413,"图片过大")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ("PNG","JPEG"):raise ValueError()
            return recognize(im)
    except (OSError,ValueError,Image.DecompressionBombError):
        raise HTTPException(422,"请检查图片")
