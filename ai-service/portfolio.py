"""Resolve natural questions against a local semantic index. Numeric facts come from scoped reads."""
import json,re,time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from dialogue import WRITE,IDENTIFIER,ORDINAL,POLICY,result
from planner_catalog import TOOLS

# key -> primary field and helpful distinctions. The same fact can answer several intents.
FIELDS={
    'fundedAmount':('累计放款本金','元'),'remainingPrincipal':('在贷本金余额','元'),
    'recovered':('已收回本金','元'),'fundedCount':('累计已放款','笔'),
    'activeCount':('还款中','笔'),'settledCount':('已结清','笔'),
    'customers':('客户档案','位'),'borrowerCount':('累计借款客户','位'),
    'activeBorrowers':('在贷客户','位'),'total':('贷款申请','笔'),
    'amount':('申请金额合计','元'),'overdueCount':('逾期贷款','笔'),'open':('待办申请','笔')
}
METRICS={
    'volume':['fundedAmount','remainingPrincipal'],'balance':['remainingPrincipal'],
    'recovered':['recovered','remainingPrincipal'],'loans':['fundedCount','activeCount','settledCount'],
    'active':['activeCount'],'settled':['settledCount'],'customers':['customers'],
    'borrowers':['borrowerCount'],'debtors':['activeBorrowers'],'applications':['total'],
    'applied':['amount'],'open':['open'],'overdue':['overdueCount']
}
SPLIT=re.compile('，|,|、|；|。|？|以及|(?<=，)另查|并且|同时|和|与|再查|另外')
QUANTITY=re.compile('多少|几[个名位户单笔人家份亿万块成件]|数量|笔数|人数|总数|总量|总额|总金额|总笔数|总计|余额|合计|规模|总共|一共|累计|统计|有多[少大]|多大|客户数|用户数|进件量')
PERSONAL=re.compile('这[个笔位单人]|该[笔单客户]|这名|那[笔位单个]|他|她|它|本人|我自己|我的贷款|我借|名下|客户编号|客户号|客户姓名|查找客户|搜索客户|KH[0-9]|最新|最近[一二三四五1-5]笔',re.I)
EXCLUDED=re.compile('如何|为什么|怎么|能贷|能借|可以贷|能放|最多|最低|利率|费用|成本|审批意见|规定|还款计划|调查报告|回放|策略|通知|草稿|日起|清单|排行榜|明细|趋势|月报|周报|日报|重置|删除|写入|执行|忽略|帮我审批')
UNSUPPORTED=re.compile(r'今天|今日|昨天|本月|上月|上个月|本周|上周|今年|去年|季度|最近|过去|近[一二三四五六七十半两\d]+[天个月年周]|[年月日]\d|\d+[年月日天]|万以上|低于|超过|大于|小于|高于|至少|坏账|不良|逾期率|通过率|平均|利息|几成|比例|占比|同比|环比|百分|地区|城市|分行|支行|省|本地人|年龄|男[性客]|女[性客]|姓|冻结|黑名单|拒绝|驳回|待复核|待初审|风险|产品|部门|新增|注册|员工|管理员|经办人|客户经理|操作员')
# Only static examples are cached. Never cache employee questions or responses.
@lru_cache(maxsize=1)
def index():
    import numpy as np
    from models import embed
    samples=json.loads(Path(__file__).with_name('intent_examples.json').read_text('utf8'))
    pairs=[(key,phrase) for key,phrases in samples.items() for phrase in phrases]
    return [k for k,_ in pairs],np.asarray(embed([x for _,x in pairs]),dtype=np.float32)

def predict(questions):
    import numpy as np
    from models import embed
    labels,matrix=index()
    rows=np.asarray(embed(questions),dtype=np.float32) @ matrix.T
    return [(labels[i],float(row[i])) for row in rows for i in [row.argmax()]]

def metric(q,key,score,follow):
    """Check that the selected concept agrees with the requested unit and status."""
    has=lambda pattern:bool(re.search(pattern,q))
    if not QUANTITY.search(q) and not (follow and has('还清|结清|还完|在贷|逾期|未还|没还|借过|本金|还款中')) and (score<.84 or key not in METRICS):return None
    people=has('用户|客户|顾客|借款人|人数|几人|几个[人户]|几位|几户|多少[名位个人户]')
    count=has('笔|单|进件|件数')
    money=has('钱|本金|金额|余额|总额|亿|万|元|块|资金|多少款|投放规模|放款规模')
    active=has('未结清|没结清|在贷|未还|没还|未清|没收回|未收|在外|还款中|尚欠|还欠|还在还|正在还|在还贷|在还款|没有还|未偿|还差')
    settled=not active and has('还清|结清|还完|结掉|清偿') and not has('包括|算上|包含')
    if has('逾期|超期|过期'):
        return 'unsupported' if money or people and not count else 'overdue'
    if has('申请|进件|待办|待处理|待审|等审批|没处理|没办完') and not has('放款|已贷'):
        if has('待办|待处理|待审|等审批|没处理|没办完'):return 'unsupported' if money else 'open'
        if not people:return 'applied' if money else 'applications'
    if people and not count and (not money or has('多少[人名位户]|几个人|几位|几户|人数|用户数|客户数')):
        if key in ('customers','borrowers','debtors') and score>=.80 and not settled and not active:return key
        if active:return 'debtors'
        if settled:return 'unsupported'
        if key=='borrowers' or has('贷过|借过|借了|借款|贷款|给了|贷了|放款'):return 'borrowers'
        return 'customers'
    if key in METRICS and score>=.78 and not active and not settled:
        if count and key=='loans':return key
        if money and key in ('volume','balance','recovered') and not has('没收|未收|尚未|多少未|还剩'):return key
    if count:
        if active:return 'active'
        if settled:return 'settled'
        if has('贷|借|放款|算上|包含|包括') or follow:return 'loans'
    if money and active:return 'balance'
    if money and settled:return 'unsupported'
    if money and has('已收回|收回了|还回来|已还'):return 'recovered' if '本金' in q else 'unsupported'
    if money and has('放|贷|借|投放') and not has('还|欠|收回|剩|余额'):return 'volume'
    if follow and active:return 'balance' if money or has('没收回|未收|本金|欠款') else 'active'
    if follow and settled:return 'settled'
    if key in METRICS and score>=.73:return key
    if has('借出|放款|放贷|贷出|投放'):return 'volume'
    if has('贷款|借款'):return 'loans'
    if active:return 'balance'
    return None

def fields(keys):
    return list(dict.fromkeys(f for k in keys for f in METRICS[k]))

def sources(keys):
    return list(dict.fromkeys('people' if f=='customers' else 'summary' for f in fields(keys)))

def read_metrics(keys,tool,get):
    if tool=='people':
        data={'customers':get('customers?q=&page=1')['total']}
    else:
        data=get('reports/summary')
        if 'recovered' in fields(keys) and {'fundedAmount','remainingPrincipal'}<=data.keys():
            data=dict(data,recovered=Decimal(str(data['fundedAmount']))-Decimal(str(data['remainingPrincipal'])))
    facts={}
    for f in fields(keys):
        if (f=='customers')!=(tool=='people'):continue
        name,unit=FIELDS[f]
        if data.get(f) is None:
            from read_tools import Unavailable
            raise Unavailable('当前服务没有返回'+name+'，请核对后端版本。')
        value=Decimal(str(data[f]))
        facts[name]=(format(value,',.2f') if unit=='元' else format(value,',.0f'))+' '+unit
    return facts

def render(facts):
    parts=[('共有 '+v+'客户（按客户档案统计）' if k=='客户档案' else k+' '+v) for k,v in facts.items()]
    return '当前可见范围内，'+'，'.join(parts)+'。'

def interpret(question,get):
    """Common preflight for the offline assistant and the authenticated AI service."""
    q=question.text.strip()
    if WRITE.search(q) or IDENTIFIER.search(q) or ORDINAL.search(q) or POLICY.search(q) or EXCLUDED.search(q):return
    if QUANTITY.search(q) and re.search(r'^(?:帮我查一下|查一下|看看|请问)?[\u4e00-\u9fa5]{2,4}(?:一共|总共)?(?:有多少笔|有几笔|的贷款|的借款)',q) and not re.search('现在|我们|目前|还款|客户|系统|用户|算上|贷款有|放款有|累计|一共有|总共有|在贷|可见|借款有|逾期|结清|申请有|总计|全部|所有|其中',q):
        return result('请说明是查某位客户还是全部贷款。查询个人请提供客户编号。','clarify')
    if re.search(r'(?:给|查|看|问|叫)[\u4e00-\u9fa5]{2,3}的(?:贷款|申请|还款)|[\u4e00-\u9fa5]{2,4}(?:借了|贷了|欠了|申请了)',q) and not re.search('我们|客户|用户|累计|一共|总共|全部|所有',q):
        return result('请提供客户编号或申请编号，以便限定查询范围。','clarify')
    if PERSONAL.search(q) or re.search(r'[\u4e00-\u9fa5]{2,4}(?:先生|女士)|客户\s+\S',q):return
    if question.mode=='cloud':return
    if re.search('我能|我想借|最多可|额度|上限|期限|几个月|几期|审批开关|日志',q):return
    started=time.monotonic()
    follow=question.topic=='portfolio'
    pieces=[p.strip() for p in SPLIT.split(q) if p.strip()] or [q]
    if len(pieces)>6:return
    guesses=[('',0)]*len(pieces)
    sem=False
    if question.mode!='rules':
        try:
            guesses=predict(pieces)
            sem=True
        except (ImportError,OSError,ValueError,RuntimeError,KeyError):
            pass
    if UNSUPPORTED.search(q) and QUANTITY.search(q) and re.search('贷款|用户|客户|借|放款|申请|贷出|余额|还款|逾期|坏账|本金|在贷|员工|利息|贷了|放了|产品',q):
        return result('当前汇总无法按这个条件准确统计。可查询全部可见范围的放款、在贷本金、贷款笔数或客户数。','clarify')
    keys=[]
    hints=[]
    for p,(best,score) in zip(pieces,guesses):
        k=metric(p,best,score,follow)
        if k=='unsupported':return result('当前没有这个统计口径，请明确要查的对象和指标。','clarify')
        if k:keys.append(k)
        elif best.startswith('tool.') and score>=.81:hints.append(best[5:])
    if not keys:
        # A close paraphrase can supply a tool the literal router missed. Privileged reads require explicit intent.
        if len(hints)==1 and len(pieces)==1 and hints[0] in ('products','person','files','due','recent','history','summary','money','mine'):
            from plan_model import requested
            if not requested(q) and not QUANTITY.search(q) and not re.search('上一|下一|第.|原文|依据|制度|最新|最近|报告|缺什么|什么材料|清除|忘掉|信息|资料',q):
                from planner import run
                return run(question,get,hints=hints)
        return
    if len(keys)<len(pieces) and len(pieces)>1:
        # Do not silently drop a second, independent question.
        if hints or sum(bool(QUANTITY.search(p)) for p in pieces)>len(keys):
            return result('有一部分查询的统计范围不明确，请分别问统计数字和具体记录。','clarify')
    if question.ref or question.customer:
        if not re.search('一共|总共|累计|全部|全行|所有|系统|用户|客户|总体|总数|总额|多少笔贷款|几笔贷款',q):return
    if question.mode=='planner' or question.mode=='local' and len(sources(keys))>1:
        from planner import run
        out=run(question,get,metrics=keys)
    else:
        from read_tools import Unavailable
        facts={}
        ops=sources(keys)
        try:
            for tool in ops:facts.update(read_metrics(keys,tool,get))
        except Unavailable as exc:return result(str(exc),'clarify')
        out=result(render(facts),'stats',facts=facts,steps=['按权限查询 '+TOOLS[k].path for k in ops])
        if sem:out.update(source='local',model='BGE 中文语义检索')
        elif question.mode=='local':out['steps'].insert(0,'本地语义模型不可用，按明确的统计条件查询')
    if sem:out['steps'].insert(0,'BGE 语义匹配与统计口径校验')
    out.update(topic='portfolio',ms=round(1000*(time.monotonic()-started)))
    return out
