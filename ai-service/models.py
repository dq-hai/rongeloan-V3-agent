"""Local inference only. Paths are never accepted from HTTP requests."""
from functools import lru_cache
from pathlib import Path
from threading import Lock
import hashlib
import json
import os
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("RONG_MODEL_HOME",ROOT/".local/models"))
LLM = Path(os.environ.get("MODEL_PATH",ROOT/"v3/.runtime/qwen.gguf"))
LLM_SHA = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
EMBED = "bge-small-zh-v1.5"
RANK = "bge-reranker-base"
_loaded = set()
_lock = Lock()


def verify(path,expected):
    with path.open("rb") as file:
        if hashlib.file_digest(file,"sha256").hexdigest()!=expected:
            raise ValueError(f"Model integrity failed: {path.name}")


class Encoder:
    def __init__(self,model):
        root=HOME/model
        manifest=json.loads((root/"manifest.json").read_text("utf8"))
        for filename in ("model.onnx","tokenizer.json"):
            verify(root/filename,manifest["files"][filename])
        self.tokenizer=Tokenizer.from_file(str(root/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        pad="<pad>" if model==RANK else "[PAD]"
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id(pad) or 0,pad_token=pad)
        opt=ort.SessionOptions()
        opt.intra_op_num_threads=4
        opt.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(root/"model.onnx"),opt,providers=["CPUExecutionProvider"])
        self.keys=[i.name for i in self.session.get_inputs()]
        _loaded.add(model)

    def run(self,texts):
        tokens=self.tokenizer.encode_batch(texts)
        arrays={k:np.asarray([getattr(t,a) for t in tokens],dtype=np.int64)
                for k,a in (("input_ids","ids"),("token_type_ids","type_ids"),("attention_mask","attention_mask")) if k in self.keys}
        return self.session.run(None,arrays)[0]


@lru_cache(maxsize=2)
def encoder(model):
    return Encoder(model)


def embed(texts):
    vectors=encoder(EMBED).run(texts)[:,0,:]
    return (vectors/np.maximum(np.linalg.norm(vectors,axis=1,keepdims=True),1e-10)).tolist()


def rerank(question,docs):
    scores=encoder(RANK).run([(question,t) for t in docs]).reshape(-1)
    return (1/(1+np.exp(-scores))).tolist()


@lru_cache(maxsize=1)
def llm():
    from llama_cpp import Llama
    verify(LLM,LLM_SHA)
    model=Llama(model_path=str(LLM),n_ctx=2048,n_threads=6,n_batch=256,verbose=False)
    _loaded.add("Qwen3-0.6B-Q8_0")
    return model


def generate(prompt):
    if not _lock.acquire(timeout=4):
        raise TimeoutError("本机推理繁忙")
    try:
        model=llm()
        text="<|im_start|>user\n"+prompt.replace("<|","")+"/no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        result=model(text,temperature=0,max_tokens=96,stop=["<|im_end|>","<|endoftext|>"])
        return result["choices"][0]["text"].strip(),result["usage"]
    finally:
        _lock.release()


def inventory():
    found={name:all((HOME/name/x).is_file() for x in ("model.onnx","tokenizer.json","manifest.json")) for name in (EMBED,RANK)}
    found["Qwen3-0.6B-Q8_0"]=LLM.is_file()
    return {k:{"present":v,"loaded":k in _loaded} for k,v in found.items()}
