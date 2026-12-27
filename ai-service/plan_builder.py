"""Turn model-selected goals into an executable dependency graph. No speculative identifiers."""
import re
from dialogue import IDENTIFIER,COUNT,number
from planner_catalog import TOOLS,StopPlan
from read_tools import search_customer
from plan_model import requested,candidates

def label(k):
    return TOOLS[k].label

def extract(text,ref,customer):
    ids=list(dict.fromkeys(IDENTIFIER.findall(text)))
    if ref and not IDENTIFIER.fullmatch(ref):raise StopPlan('申请编号无效')
    if len(ids)>5:raise StopPlan('一次最多核对五笔申请。')
    if len(set(re.findall(r'KH[0-9]+',text,re.I)))>1:raise StopPlan('请一次指定一位客户，避免混用档案。')
    key=next((key for part in re.split('[，,、；。]|然后|并且|再查|并查|以及',text)
              if (key:=search_customer(part))),None)
    if not key and (code:=re.search(r'KH[0-9]+',text,re.I)):key=code[0]
    if key:key=re.split('并|和|以及|再看|再查|同时',key)[0].strip()
    if key and ids:raise StopPlan('请分别指定申请或客户查询，避免混用两个对象。')
    latest=bool(re.search('最新|最近.{0,3}笔|刚提交',text)) and not ids
    if not ids and ref and not latest and not key:ids=[ref]
    count=COUNT.search(text)
    num=number(count[1]) if count else 1
    if not 1<=num<=5:raise StopPlan('一次最多核对五笔申请，请缩小范围。')
    product=re.search(r'产品(?:编号|详情|ID|号)?\s*[:：#]?\s*(\d{1,15})',text,re.I)
    version=re.search(r'(?:版本|回放|[vV])\s*[:：]?\s*([1-9]\d{0,8})',text)
    request=re.search(r'(?:请求编号|请求号|回执|#)\s*[:：#]?\s*([a-zA-Z0-9_-]{1,80})(?![a-zA-Z0-9_/.-])',text)
    return dict(refs=ids,key=key,customer=0 if ids or key or latest and '该客户' not in text else customer,
                count=num,latest=latest,product=product[1] if product else '',version=version[1] if version else '',
                request=request[1] if request else '')

def build(job):
    text=job.text
    args=job.args
    if job.metrics:
        from portfolio import sources
        tools=sources(job.metrics)
        ordered=job.choose(tools)
        job.pending=list(dict.fromkeys(ordered+tools))
        job.deps={k:[] for k in job.pending}
        job.source=None
        return
    explicit=list(dict.fromkeys(requested(text)+job.hints))
    if not args['key'] and re.search('(?:查询|查找|搜索)客户(?:档案|信息|资料|详情)',text) and not (args['refs'] or args['latest'] or args['customer']):
        raise StopPlan('请提供客户姓名、客户编号或申请编号。')
    if args['refs'] and re.search('这笔|详情|期限|期数|进度|多少钱|金额|几期',text) and not explicit:explicit.append('case')
    if args['key'] and 'people' not in explicit:explicit.append('people')
    if (args['key'] or args['customer']) and '档案' in text and 'person' not in explicit:explicit.append('person')
    if args['refs'] and re.search('这[个人位]|他|她',text) and re.search('信息|资料|档案',text) and 'person' not in explicit:explicit.append('person')
    if args['latest'] and 'recent' not in explicit:explicit.append('recent')
    if 'recent' in explicit and (args['key'] or args['customer']):
        explicit.remove('recent')
        if 'history' not in explicit:explicit.append('history')
    if args['refs'] and 'recent' in explicit:explicit.remove('recent')
    if args['key'] and 'history' not in explicit and any(TOOLS[k].requires=='case' for k in explicit):
        explicit.append('history')
    choices=candidates(text,explicit)
    proposed=job.choose(choices)
    # For precise requests ignore speculative reads outside the named subjects.
    broad=bool(re.search('综合|全面|尽调|调查报告|评估一下|帮我分析|是否值得关注|整体情况',text))
    allowed=set(explicit)
    if broad or not explicit:allowed.update(choices)
    if broad and (args['refs'] or args['latest']) and 'case' not in explicit:
        explicit.insert(0,'case')
    if not explicit and args['refs'] and re.search('核查|分析|审查|调查|查看',text):explicit.append('case')
    if not explicit and not re.search('申请|贷款|客户|还款|贷后|经营|借款|产品|风险|信贷|审批|催收|业务|合同|欠|综合|评估|账|负担|生意|RE[0-9a-fA-F]',text):
        raise StopPlan('请说明要查询的信贷业务和对象。')
    goals=[k for k in proposed if k in allowed]
    if set(proposed)-allowed:job.notes.append('已过滤超出问题范围的工具')
    missing=[k for k in explicit if k not in goals]
    if missing and proposed:job.notes.append('补齐明确要求：'+'、'.join(map(label,missing)))
    goals+=missing
    if not goals:raise StopPlan('未能确定要执行的查询，请明确要查的业务。')
    deps={k:[] for k in goals}
    def needs(tool,source):
        if source not in deps:deps[source]=[]
        if source not in deps[tool]:deps[tool].append(source)
    linked=bool(args['key'] or args['customer'])
    case_source='history' if linked else 'recent' if args['latest'] else next(
        (k for k in ('due','alerts','history') if k in goals),None)
    for k in list(goals):
        want=TOOLS[k].requires
        if k=='files':needs(k,'person');needs(k,'case')
        if want=='customer' and not linked:needs(k,'case')
        if want=='product' and not args['product']:
            if args['refs'] or args['latest']:needs(k,'case')
            else:needs(k,'products')
        if k=='history' and (args['refs'] or args['latest'] and not linked) and not re.search('工作台|所有申请|全部申请',text):
            needs(k,'case')
        if want=='version' and not args['version']:
            if re.search('当前|现行|生效',text):needs(k,'active')
            else:raise StopPlan('请指定回放版本，例如“策略回放 1”。')
        if want=='request' and not args['request']:raise StopPlan('查询回执需要请求编号。')
    for k in list(deps):
        if k in ('history','actions','person') and args['key']:needs(k,'people')
        if TOOLS[k].requires=='case' and not args['refs']:
            if not case_source:raise StopPlan('请先指定申请编号，或说明要查哪一笔申请。')
            needs(k,case_source)
    if 'person' in deps and not linked:needs('person','case')
    if 'money' in deps and 'case' in deps:needs('money','case')
    if len(deps)>9:raise StopPlan('本次计划超过九个工具，请拆分问题。')
    # Stable topological order respects the model's ordering among independent operations.
    order=[]
    while len(order)<len(deps):
        ready=[k for k,v in deps.items() if k not in order and set(v)<=set(order)]
        if not ready:raise StopPlan('任务依赖不明确，请分别查询。')
        order.append(ready[0])
    job.explore=broad
    job.deps={k:deps[k] for k in order}
    job.source=case_source
    job.pending=order.copy()
