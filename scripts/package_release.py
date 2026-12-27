"""Package only project sources, fixtures, templates and guides, and verify their hashes."""
from pathlib import Path
import hashlib,json,os,re,zipfile
root=Path(__file__).resolve().parents[1]
out=root/'outputs'
out.mkdir(exist_ok=True)
target=out/'融e贷V3-语义统计查询-源码和文档.zip'
exclude={'target','__pycache__','.pytest_cache','node_modules','.runtime','dist','.venv','.local','.git','.idea','.vscode'}
extensions=set('.conf .css .html .py .ts .java .xml .MockMaker .md .cmd .cjs .json .yml .yaml .vue .ps1 .txt .in .lock'.split())
def selected(path):
    if path.name in {'Dockerfile','.dockerignore','.gitignore'}:return True
    if path.as_posix() in ['v3/tests/example.png','deploy/.env.example']:return True
    if path.name.startswith('.') or path.suffix not in extensions|{'.sql'}:return False
    if path.suffix=='.sql':return path.parent.name=='migration' and re.match(r'^V\d+__\w+\.sql$',path.name)
    return True
files={}
for name in ['backend','ai-service','v3','tests','docs','database','scripts','deploy']:
    for folder,dirs,names in os.walk(root/name):
        dirs[:]=[d for d in dirs if d not in exclude and not d.startswith('.') and not (Path(folder)/d).is_symlink()]
        for item in names:
            file=Path(folder)/item
            path=file.relative_to(root)
            if file.is_symlink() or (root/name) not in file.resolve().parents:raise ValueError(path)
            if selected(path):files[path.as_posix()]=file.read_bytes()
files['.gitignore']=(root/'.gitignore').read_bytes()
files['README.md']='# 融e贷 V3\n\n从[交付目录](docs/README.md)阅读使用手册和开发教程。独立源码包不包含数据库、模型和已安装依赖。首次准备参照[部署说明](docs/DEPLOYMENT.md)。\n'.encode()
for p in ['docs/README.md','docs/USER_GUIDE.md','docs/DEPLOYMENT.md','docs/learn/README.md']+[f'docs/learn/{n:02}.md' for n in range(1,23)]:
    for link in re.findall(r'\]\(([^#)]+)\)',files[p].decode()):
        if '://' not in link:
            assert (root/Path(p).parent/link).resolve().relative_to(root).as_posix() in files,(p,link)
values=[]
private=root/'.local/deploy/.env'
if private.is_file():
    values=[v.encode() for line in private.read_text('utf8').splitlines() if '=' in line for k,v in [line.split('=',1)]
            if len(v)>=16 and k.endswith(('PASSWORD','KEY','SECRET'))]
for path,raw in files.items():
    if any(v in raw for v in values) or b'-----BEGIN '+b'PRIVATE KEY-----' in raw:raise ValueError('private data: '+path)
    if path.endswith('.example'):
        assert not re.search(rb'(PASSWORD|KEY|SECRET)=\S+',raw)
    if raw.startswith(b'SQLite format 3'):raise ValueError(path)
def digest(data):return hashlib.sha256(data).hexdigest()
manifest={k:digest(v) for k,v in sorted(files.items())}
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
    for k,v in sorted(files.items()):z.writestr(k,v)
    z.writestr('SHA256.json',json.dumps(manifest,indent=2,ensure_ascii=False).encode('utf8'))
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    assert all(digest(z.read(k))==v for k,v in json.loads(z.read('SHA256.json')).items())
    assert len(z.namelist())==len(manifest)+1
h=digest(target.read_bytes())
target.with_suffix('.zip.sha256').write_text(h+'  '+target.name+'\n',encoding='utf8')
print(len(files),'source entries, verified',target.stat().st_size,'bytes',h)
