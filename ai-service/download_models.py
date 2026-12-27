"""Fetch only tokenizers and ONNX weights, checking ModelScope's file hashes."""
import hashlib
import json
from pathlib import Path
import urllib.request
import shutil
import concurrent.futures

OUT=Path(__file__).resolve().parents[1]/".local/models"

def fetch(model):
    url="https://modelscope.cn/api/v1/models/"+model+"/repo/files?Recursive=true"
    with urllib.request.urlopen(url,timeout=25) as req:
        files={f["Path"]:f for f in json.load(req)["Data"]["Files"]}
    selected=next((k for k in ("onnx/model_quantized.onnx","onnx/model_int8.onnx","onnx/model.onnx")
                   if k in files and files[k]["Size"]<400_000_000),None)
    if not selected:raise ValueError("No compact ONNX weight under 400 MB")
    folder=OUT/model.split("/")[1]
    folder.mkdir(parents=True,exist_ok=True)
    manifest={"model":model,"files":{}}
    for path,file in [(selected,"model.onnx"),("tokenizer.json","tokenizer.json")]:
        target=folder/file
        sha=files[path]["Sha256"]
        if not sha:raise ValueError("missing checksum")
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=sha:
            temp=target.with_suffix(".partial")
            link="https://modelscope.cn/models/"+model+"/resolve/master/"+path
            with urllib.request.urlopen(link,timeout=120) as req,temp.open("wb") as stream:
                shutil.copyfileobj(req,stream)
            if hashlib.sha256(temp.read_bytes()).hexdigest()!=sha:raise ValueError("checksum mismatch "+path)
            temp.replace(target)
        manifest["files"][file]=sha
        print(model,file,target.stat().st_size,sha,flush=True)
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2),"utf8")

if __name__=="__main__":
    with concurrent.futures.ThreadPoolExecutor(2) as jobs:
        list(jobs.map(fetch,["Xenova/bge-small-zh-v1.5","Xenova/bge-reranker-base"]))
