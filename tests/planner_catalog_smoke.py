from planner_catalog import TOOLS,LABELS,Reader,check_path,StopPlan
import re,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
paths=re.findall(r'^\| \d\d \| /([^ ]+) \|', (root/'docs/AGENT_READ_API.md').read_text('utf8'),re.M)
shape=lambda path:re.sub(r'\{\w+\}','{}',path)
assert len(TOOLS)==len(LABELS)==len(paths)==26
assert sorted(map(shape,paths))==sorted(shape(v.path) for v in TOOLS.values())
for k,s in TOOLS.items():
    check_path(k,s.path.format(case="RE12345",id=1,version=1,request="r-123",file='a'*8+'-bbbb-cccc-dddd-'+'e'*12))
for k,s in [('case','cases/../staff'),('me','identity/me?role=ALL'),('case','cases/RE12345#logs'),
            ('people','customers?page=0'),('people','customers?page=1&page=1'),('products','https://localhost/products'),
            ('product','products/1?version=0'),('receipt','receipts/a%2Fb'),('files','customers/2/materials/'+'-'*36)]:
    try:check_path(k,s)
    except ValueError:pass
    else:raise AssertionError(s)
calls=[]
get=Reader(lambda path:calls.append(path),time.monotonic()+5)
get.allowed={'case'}
get('cases/RE12345')
get('cases/RE12345')
try:get('staff')
except ValueError:pass
else:raise AssertionError()
assert len(calls)==1
get.deadline=0
try:get('cases/RE12346')
except StopPlan:pass
else:raise AssertionError()
print('26 registered GET shapes, parameter, scope, deadline and dedup checks OK')
