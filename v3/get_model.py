"""Explicit one-time download. No model is fetched during startup."""
from pathlib import Path
import hashlib,urllib.request,shutil,tempfile
target=Path(__file__).resolve().parent/'.runtime/qwen.gguf'
target.parent.mkdir(exist_ok=True)
expected='9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
def checksum(file):
    with file.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
if target.exists():
    if checksum(target)!=expected:raise SystemExit('Existing model checksum mismatch. Kept original.')
    print('Qwen3-0.6B Q8_0 SHA-256 OK')
else:
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        part=Path(temp)/'model.part'
        for url in ['https://modelscope.cn/models/Qwen/Qwen3-0.6B-GGUF/resolve/master/Qwen3-0.6B-Q8_0.gguf','https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf']:
            try:
                with urllib.request.urlopen(url,timeout=90) as r, part.open('wb') as f:shutil.copyfileobj(r,f)
                if checksum(part)!=expected:raise ValueError('Checksum mismatch')
                part.replace(target)
                print('Qwen3-0.6B Q8_0 ready')
                break
            except (OSError,ValueError) as e:print(e)
        else:raise SystemExit('No verified model downloaded')
