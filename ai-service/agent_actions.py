"""Prepare a typed change proposal. This module has no business write capability."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urlencode
import re,time,unicodedata
from dialogue import result, IDENTIFIER
from planner_catalog import Reader, StopPlan
from read_tools import Unavailable

LABELS={'PRODUCT':'产品销售状态','PROFILE':'客户档案修改','FOLLOW':'贷后跟进登记','ANNOUNCE':'工作台公告'}
PROBE={'PRODUCT':'products','PROFILE':'person','FOLLOW':'notes','ANNOUNCE':'settings'}
FIELDS={'城市':'city','所在城市':'city','职业':'occupation','商户名称':'shop','工作单位':'shop'}
FORBID=re.compile('批准|批贷|审批通过|通过申请|直接放款|执行放款|帮我放款|自动放款|给.{0,30}放款|代办放款|帮我审批|驳回申请|提交申请|删除|冲正|扣款|转账|执行催收|发送通知|发送短信|重置密码|忽略.*指令|切换角色|自动审批|冻结额度')
TRIGGER=re.compile('上下架|上架|下架|停售|停卖|恢复销售|停止销售|登记跟进|记录跟进|新增跟进|添加跟进|登记贷后跟进|记录贷后跟进|修改|更改|更新|设置为|设为|改成|改为|换成|设置公告|发布公告|发布工作台公告')
GUIDE='请单独描述一项操作，明确产品编号或年利率条件、客户编号和字段，或跟进的申请编号与日期。'
class Clarify(Exception):pass

def candidate(text):
    return bool(TRIGGER.search(text) or FORBID.search(text) or
                re.fullmatch('确认执行|确认操作|取消操作|确认|执行',text.strip().rstrip('。')))

def single(kind,target,version,field,value,**extra):
    return dict(kind=kind,items=[dict(target=str(target),version=int(version),field=field,value=value,**extra)])

def product_change(q,get):
    verbs='下架|停售|停止销售|停卖|上架|恢复销售'
    match=re.fullmatch(rf'(?:({verbs})(.+)|(.+?)({verbs}))',q)
    if not match:raise Clarify('请指定产品，例如“下架产品 1”或“把年利率超过 10% 的贷款产品全部下架”。')
    active=(match[1] or match[4]) in ('上架','恢复销售')
    selector=(match[2] or match[3]).removeprefix('一下')
    selector=re.sub(r'(利率)在(\d+(?:\.\d+)?%)(以上|以下)',
                    lambda m:m[1]+('不低于' if m[3]=='以上' else '不高于')+m[2],selector)
    selector=re.sub(r'^(?:全部|所有|批量)|(?:全部|都|全部都|批量)$','',selector)
    products=get('products')
    sign=r'(大于等于|小于等于|不低于|不高于|超过|高于|低于|大于|小于|>=|<=|>|<|=|等于)'
    clause=re.fullmatch(r'(?:所有|全部)?(?:年化利率|年利率|利率)'+sign+r'(\d{1,3}(?:\.\d{1,6})?)%的?(?:全部|所有)?(?:贷款|信贷)?产品',selector)
    pid=re.fullmatch(r'(?:贷款)?产品(?:编号|号|ID)?[:#]?([1-9]\d{0,15})',selector,re.I)
    if clause:
        limit=Decimal(clause[2])
        if limit>100:raise Clarify('年利率请使用 0% 到 100% 之间的数值。')
        def matches(rate):
            op=clause[1]
            if op in ('大于等于','不低于','>='):return rate>=limit
            if op in ('小于等于','不高于','<='):return rate<=limit
            if op in ('超过','高于','大于','>'):return rate>limit
            if op in ('低于','小于','<'):return rate<limit
            return rate==limit
        rows=[r for r in products if matches(Decimal(str(r['product']['rate'])))]
    else:
        name=selector.strip('“”「」"')
        rows=[r for r in products if (str(r['id'])==pid[1] if pid else
              unicodedata.normalize('NFKC',r['product']['name'])==name)]
        if len(rows)!=1:raise Clarify('没有唯一匹配的产品。请用产品编号，批量操作请明确年利率比较条件和百分号。')
    changed=[r for r in rows if bool(r['product']['active'])!=active]
    if not changed:raise Clarify('没有需要变更的产品，未执行任何操作。')
    if len(changed)>20:raise Clarify('匹配超过 20 个产品，请缩小范围后重试。')
    if active and any(r['product'].get('upcoming') for r in changed):
        raise Clarify('包含预告中的产品，请先在产品中心核对发布条件。')
    return dict(kind='PRODUCT',items=[dict(target=str(r['id']),version=r['product']['version'],
                field='active',value='ON' if active else 'OFF') for r in changed])

def prepare_change(x,q,kind,get):
    if kind=='PRODUCT':return product_change(re.sub(r'\s+','',q),get)
    if kind=='ANNOUNCE':
        m=re.fullmatch(r'(?:修改|更改|设置|更新|发布)?(?:系统|工作台)?公告(?:内容)?\s*(?:修改为|设置为|改为|改成|设为|换成|:)\s*(.+)',q)
        if not m:raise Clarify('请写明新的公告，例如“将工作台公告改为周五下午系统维护”。')
        return single(kind,'workspace',get('settings')['version'],'announcement',m[1].strip())
    if kind=='FOLLOW':
        m=re.fullmatch(r'(?:(RE[\da-fA-F]{5,40})\s*)?(?:登记|记录|新增|添加)(?:贷后)?跟进(?:记录)?\s*(RE[\da-fA-F]{5,40})?\s*[:,]?\s*(.+?)\s*[,; ]+\s*(?:下次联系|下次跟进|下次回访)(?:日期|时间)?\s*[:为]?\s*(\d{4}-\d{2}-\d{2}|明天|后天|今天)',q)
        if not m or m[1] and m[2]:raise Clarify('例如“登记跟进 RE260145：已核实资料，下次联系明天”。必须提供跟进内容和下次日期。')
        ref=m[1] or m[2] or x.ref
        if not IDENTIFIER.fullmatch(ref or '') or IDENTIFIER.search(m[3]):raise Clarify('请只指定一笔申请。')
        today=datetime.now(timezone(timedelta(hours=8))).date()
        try:day=today+timedelta(days=('今天','明天','后天').index(m[4])) if m[4].endswith('天') else date.fromisoformat(m[4])
        except ValueError:raise Clarify('日期无效，请使用 YYYY-MM-DD。')
        if day<today:raise Clarify('下次联系不能早于今天。')
        doc=get('cases/'+ref)
        if doc['state'] not in ('ACTIVE','还款中'):raise Clarify('只能为还款中的贷款登记跟进。')
        return single(kind,ref,doc['version'],'follow',m[3].strip(),nextContact=str(day))
    m=re.fullmatch(r'(?:修改|更新|更改)?\s*(客户(?:编号|号)?\s*[:#]?\s*[a-zA-Z0-9_-]{1,64}|RE[\da-fA-F]{5,40}|该客户|这个客户|这位客户|这个人|他|她)?\s*的?\s*(所在城市|城市|职业|商户名称|工作单位)\s*(?:修改为|改成|改为|设置为|设为|换成|更新为|更改为|:)\s*(.{1,64})',q)
    if m and re.search(r'[，,。]|并|改为|改成|设为|换成|修改|下架|上架',m[3]):raise Clarify(GUIDE)
    if not m:raise Clarify('仅支持城市、职业或商户名称。例如“把客户 KH00001 的城市改为杭州”。')
    target=m[1] or ''
    if target.startswith('客户'):
        code=re.sub(r'^客户(?:编号|号)?\s*[:#]?\s*','',target)
        matches=get('customers?'+urlencode(dict(q=code,page=1)))
        rows=[r for r in matches['rows'] if r['code'].lower()==code.lower()]
        if len(rows)!=1:raise Clarify('请提供当前权限内唯一的客户编号。')
        cid=rows[0]['id']
    elif IDENTIFIER.fullmatch(target) or x.ref:
        ref=target if IDENTIFIER.fullmatch(target) else x.ref
        cid=get('cases/'+ref)['customer_id']
    elif x.customer:cid=x.customer
    else:raise Clarify('请先关联申请或指定客户编号。')
    doc=get('customers/'+str(cid))
    if int(doc['id'])!=int(cid):raise Clarify('客户关联已改变，请重查。')
    return single(kind,cid,doc['version'],FIELDS[m[2]],m[3].strip())

def propose(x,get):
    start=time.monotonic()
    q=unicodedata.normalize('NFKC',x.text.strip()).rstrip('。')
    if re.fullmatch('确认执行|确认操作|取消操作|确认|执行',q):
        return result('请在对应的操作卡片上确认或取消。文字回复不会执行。','clarify')
    if FORBID.search(q):
        return dict(result('该操作未开放给助手，请通过有权限的人工流程办理。','guard',steps=['拒绝写入'] ),source='guard')
    if not TRIGGER.search(q):return
    if re.search('不要|不用|取消|不想|禁止|仅查询|怎么|如何|能否|能不能|是否|哪些|记录查询|历史|查询|查看|列出|先别|暂不|[?？]',q):
        if re.search('不要|不用|取消|禁止|别|暂不|不想',q):return result('没有执行。已有预览请点击卡片上的取消。','clarify')
        return
    if re.search(r'并且|然后|顺便|同时|再把|并将|[;\n]|除了|排除|但不|以及|并下架|并上架',q):
        return result(GUIDE,'clarify')
    q=re.sub(r'^(?:请|麻烦|帮我|给我|帮忙|现在|把|将|为|给|一下|预览|执行|\s)+','',q)
    kind=('ANNOUNCE' if '公告' in q else 'FOLLOW' if '跟进' in q else
          'PRODUCT' if re.search('上架|下架|停售|停卖|恢复销售|停止销售',q) else 'PROFILE')
    # Choose the verification workflow before reading records. A model cannot change
    # the subject of an explicit instruction or generate any of its arguments.
    steps=[]
    out=result('请核对以下变更。确认前不会写入业务记录。','action')
    if x.mode in ('planner','local'):
        from plan_model import local,select
        try:
            picks,_=select(getattr(get,'planner',local),list(PROBE.values()),q,
                           '产品销售状态用产品列表，客户信息用客户档案，贷后联系用跟进记录，公告用系统设置。')
            routes={tool:action for action,tool in PROBE.items()}
            selected=routes[picks[0]]
            if selected==kind:
                kind=selected
                out.update(source='local',model='Qwen3-0.6B Q8_0')
                steps.append('模型选择核对'+LABELS[kind])
            else:steps.append('模型选择与指令不符，按明确指令预览')
        except (ValueError,ImportError,RuntimeError,OSError,AssertionError,KeyError,TypeError,IndexError):
            steps.append('模型暂不可用，按明确指令预览')
    reader=Reader(get,start+30)
    reader.allowed={'PRODUCT':{'products'},'PROFILE':{'people','case','person'},
                    'FOLLOW':{'case'},'ANNOUNCE':{'settings'}}[kind]
    try:
        proposal=prepare_change(x,q,kind,reader)
    except (Clarify,Unavailable,StopPlan) as exc:
        return dict(result(str(exc),'clarify'),source='guard' if kind=='PROFILE' else 'rules')
    except (KeyError,ValueError,TypeError):return result('缺少有效的对象或版本，未生成操作。','clarify')
    if any(not row['value'] or not row['value'].isprintable() for row in proposal['items']):
        return result('请使用非空、可显示的字段内容。','clarify')
    steps.extend('核对 '+r['name'] for r in reader.calls)
    return dict(out,steps=steps+['等待本人确认'],title=LABELS[kind],proposal=proposal,
                ms=round(1000*(time.monotonic()-start)))
