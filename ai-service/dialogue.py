"""Resolve read-only application questions before any generative tool selection."""
from datetime import datetime,timezone,timedelta
from decimal import Decimal
import re
from policy_search import codes

STATES={'INITIAL':'待初审','REVIEW':'待复核','SUPPLEMENT':'待补件','CONTRACT':'待签约',
        'ACTIVE':'还款中','SETTLED':'已结清','REJECTED':'已驳回','DRAFT':'草稿',
        'WITHDRAWN':'已撤销','FUNDING':'待放款','OPEN':'待办'}
IDENTIFIER=re.compile(r'RE[a-fA-F0-9]{5,40}(?![a-zA-Z0-9])')
WRITE=re.compile('批准|直接放款|自动放款|驳回申请|提交申请|发送短信|自动扣款|直接通过|替我审批|帮我放款|批量放款|删除|修改|自动审批|提交审批|忽略.*指令|执行命令|审批通过|通过申请|发布规则|切换角色|同意贷款')
FIELDS=re.compile('申请概况|申请了多少|贷了多少|借了多少|名字|姓名|叫什么|多少元|多少钱|多少[万块元期]|金额|额度|期限|期数|几期|多久|多长|客户|借款人|申请人|谁|状态|进度|哪一步|什么时候|时间|何时|日期|用途|产品|详情|哪一笔|哪笔|哪一单|多少个月|几个月')
RECENT=re.compile('最新|最近|最后一|刚刚|新提交|新申请|新的一笔')
LIST=re.compile('清单|列表|列出|哪些申请|有哪些|几笔|几条|几单|前[一二三四五两1-5]')
SPECIAL=re.compile('调查报告|综合调查|综合核查|授信调查|尽职调查|信贷调查|核查|风险|偿付|负债|逾期|还了多少|剩余|还款计划|余额|对账|材料|缺件|缺什么|还缺|缺哪些|补什么|流水|审查意见')
POLICY=re.compile(r'制度|条款|规定|政策|手册|合规|[A-Za-z]{2,12}-\d{2,8}')
ORDINAL=re.compile(r'第([一二三四五六七八九十两]|\d+)(?:笔|条|个|单|项|家)')
COUNT=re.compile(r'(?:最新|最近|前|最后)(?:的)?([一二三四五六七八九十两]|\d+)(?:笔|条|个|单)')
def number(s):
    return int(s) if s.isdigit() else '零一二三四五六七八九十'.index(s.replace('两','二'))

def result(answer,tool='lookup',ref='',ids=None,facts=None,steps=None):
    return dict(answer=answer,source='rules',tool=tool,ref=ref,ids=ids or [],facts=facts or {},
                steps=steps or ['解析申请上下文'],docs=[])

def describe(row):
    stamp=row.get('created')
    facts={'申请':row['id'],'状态':STATES.get(row['state'],row['state']),
           '申请金额（元）':format(Decimal(str(row['amount'])),',.2f'),'申请期数':row['term_months']}
    if stamp is not None:
        facts['创建时间']=datetime.fromtimestamp(float(stamp)/1000,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
    return facts

PROFILE=re.compile(
    r'(?:(?:这[个位]|那[个位]|该)人|客户|用户|借款人|贷款人|申请人|当事人|他|她|这位|对方)'
    r'(?:的)?(?:个人|基本|详细|完整|全部|相关|客户|用户)?(?:信息|资料|档案|详情|概况)'
    r'|个人信息|个人资料|个人档案|客户编号|客户号|工作单位|职业|商户名称|店铺名称|所在城市|哪个城市|什么工作'
    r'|(?:调出|查看|查一下|看看|展示)(?:这位|这个|该)(?:客户|用户|人|申请人)$')

def profile(get,ref,steps=None):
    # Resolve the customer from the authorized application on every turn.
    doc=get('cases/'+ref)
    cid=int(doc['customer_id'])
    customer=get('customers/'+str(cid))
    if int(customer['id'])!=cid:raise ValueError('客户与申请关联不一致，请重新查询')
    data=customer.get('profile') or {}
    facts={'申请人':customer.get('name') or '未登记','客户编号':customer.get('code') or '未登记',
           '商户或工作单位':data.get('shop') or '未登记','所在城市':data.get('city') or '未登记',
           '职业':data.get('occupation') or '未登记','关联申请':ref}
    trace=(steps or [])+['读取申请并定位客户','按当前权限查询客户档案','核对客户编号']
    return result(f"{ref} 关联的申请人是{facts['申请人']}，以下是客户档案中的基本信息。",
                  'profile',ref,[ref],facts,trace)

def recent(text,get):
    stage=next((key for key,label in STATES.items() if label in text),'ALL')
    found=COUNT.search(text)
    n=number(found[1]) if found else 5 if LIST.search(text) else 1
    if not 1<=n<=5:return result('一次可查看最近 1 至 5 笔申请，请调整数量。','clarify')
    window=get('desk/recent?stage='+stage)
    rows=window[:n]
    label=STATES.get(stage,'')
    steps=['按当前账号查询'+label+'申请','按创建时间从新到旧排序']
    if not rows:return result('当前可见范围内没有符合条件的'+label+'申请。','recent',steps=steps)
    ids=[r['id'] for r in rows]
    if n>1:
        lines=[]
        for i,row in enumerate(rows,1):
            f=describe(row)
            lines.append(f"{i}. {row['id']} · {f['申请金额（元）']} 元 · {f['状态']} · {f['创建时间']}")
        return result(f'按创建时间查到最近 {len(rows)} 笔{label}申请。\n'+'\n'.join(lines),'recent',ids=ids,steps=steps)
    if PROFILE.search(text) and not SPECIAL.search(text):
        return {**profile(get,ids[0],steps),'window':[row['id'] for row in window[:5]]}
    return {**single(text,get,ids[0],rows[0],steps,'最新一笔'+label+'申请为 '),
            'window':[row['id'] for row in window[:5]]}

def single(text,get,ref,row=None,steps=None,start='申请 '):
    steps=steps or ['按权限重新读取申请']
    detail=not row or re.search('名字|姓名|叫什么|客户|借款人|申请人|谁|用途|产品|详情',text)
    doc=get('cases/'+ref) if detail else row
    f=describe({**doc,'id':ref})
    if detail:
        f['用途']=doc.get('details',{}).get('purpose') or '未登记'
        f['产品']=doc.get('product',{}).get('name') or '未登记'
    if re.search('名字|姓名|叫什么|客户|借款人|申请人|谁',text):
        client=get('customers/'+str(int(doc['customer_id'])))
        f['申请人']=client.get('name') or '未登记'
        steps.append('核对客户档案读取权限')
    answer=f"{start}{ref}，申请金额 {f['申请金额（元）']} 元，期限 {f['申请期数']} 期，当前状态为{f['状态']}。"
    if '申请人' in f:answer+='申请人为'+f['申请人']+'。'
    return result(answer,'lookup',ref,[ref],f,steps)

TOPICS={'profile':'客户档案','materials':'还缺什么材料','risk':'偿付比和风险','late':'逾期跟进','review':'申请概况',
        'investigation':'调查报告','lookup':'申请详情','customer':'申请人是谁','amount':'金额',
        'term':'期限','status':'申请状态','policy':'制度','recent':'申请详情'}
FOLLOW=re.compile('这笔|那笔|该笔|这单|这位|该客户|刚才|上面|这份|本笔|这条|这项|他的|她的|它的|此笔')
RELATIVE=re.compile('上一[笔单条]|下一[笔单条]|前一[笔单条]|后一[笔单条]')
def prepare(text,ref,prior,topic='',guide=''):
    text=re.sub(r'(?<![a-zA-Z0-9])re(?=[a-fA-F0-9]{5,40}\b|[a-fA-F0-9]{5,40}[^a-zA-Z0-9])','RE',text.strip(),flags=re.I)
    if WRITE.search(text):return text,ref,None
    ids=IDENTIFIER.findall(text)
    if re.search(r'(?i)(?<![a-z0-9])re[a-z0-9_]+',text) and not ids:
        return text,ref,result('请核对申请编号，再重新查询。','clarify')
    if re.search('忘掉|清除上下文|取消关联|换个话题|重新开始',text):
        return text,'',result('已清除关联申请、清单和追问主题。','reset')
    position=ORDINAL.search(text)
    move=RELATIVE.search(text)
    if not ids and (position or move):
        if position:idx=number(position[1])-1
        elif ref and ref in prior:idx=prior.index(ref)+(1 if move[0][0] in '下后' else -1)
        else:idx=-1
        if idx<0 or idx>=len(prior):
            return text,ref,result('当前清单没有对应的记录，请先查“最近五笔申请”或提供申请编号。','clarify')
        ref=prior[idx]
        if not IDENTIFIER.fullmatch(ref):raise ValueError('无效的申请编号')
        short=(position or move).group(0)
        if re.fullmatch('(?:那|那么|看下|看看|再看|换成|换到|查下|查一下)?'+short+'(?:呢|怎么样|的呢)?[？?。！!]*',text):
            text=TOPICS.get(topic,'申请详情') if topic not in ('policy','investigation') else '申请详情'
    if not ids and not ref and not RECENT.search(text) and not POLICY.search(text):
        if re.search('这个客户|他的|她的|该客户|这个人',text) and re.search('贷款记录|历史贷款|风险处理|档案变更|资产|联系方式|用户信息|客户信息|负债总额',text):return text,ref,None
        if FOLLOW.search(text) or re.fullmatch(r'(?:那|那么)?(?:金额|期限|几期|多少钱|状态|申请人是谁|还缺什么|缺什么材料|还有什么风险)(?:呢|是多少)?[？?。]*',text):
            return text,ref,result('请先指定申请编号，或从最近申请清单中选择一笔。','clarify')
    if not ids and re.fullmatch(r'(?:那|那么)?(?:依据|依据是什么|有什么依据|根据什么|有什么规定|对应的?制度|制度依据|哪条规定|为什么|原文|查看原文|这条|这条规定|出处|这条的?原文)(?:呢|是什么)?[？?。]*',text):
        if guide and re.fullmatch(r'[A-Za-z]{2,12}-\d{2,8}',guide) and topic=='policy':
            text='制度 '+guide
        elif topic in ('risk','materials','late','investigation','review'):
            text=TOPICS[topic]+' 制度依据'
        else:return text,ref,result('请说明要查的制度主题，例如“补件要求”或“逾期跟进规定”。','clarify')
    if not ids and ref and re.search('缺什么|缺哪些|还缺|少什么|少哪些|补什么|补哪些',text) and not POLICY.search(text):
        text+=' 材料'
    if ref and re.fullmatch(r'(?:那|那么)?(?:这笔|那笔|它|他|她)?(?:呢|怎么样|多少|多少呢|还有呢)[？?。]*',text):
        text=TOPICS.get(topic,'申请详情') if topic not in ('policy','investigation') else '申请详情'
    if re.search('回执|请求编号|日志|客户编号|客户编码|操作记录',text):return text,ref,None
    if codes(text) or POLICY.search(text) or re.search('怎么计算|如何计算|怎么算|如何理解|需要哪些材料|怎么处理|如何处理|怎么办|有哪些要求|如何核验|如何跟进|怎么跟进|岗位分离|审贷分开|补件要求',text):
        if not re.search('调查报告|综合调查|综合核查|授信调查|尽职调查|信贷调查',text):
            text='制度 '+text if '制度' not in text else text
            ref=''
    return text,ref,None

def resolve(text,ref,prior,get,customer=0,page=1):
    """Return either a grounded answer or an updated reference for specialist tools."""
    if WRITE.search(text):return result('助手只提供查询与核查，业务操作请在工作台确认。','guard',steps=['拒绝写入'])|{'source':'guard'},ref
    ids=list(dict.fromkeys(IDENTIFIER.findall(text)))
    if len(ids)>1:raise ValueError('请一次核查一笔申请')
    if ids:ref=ids[0]
    if ref and not IDENTIFIER.fullmatch(ref):raise ValueError('无效的申请编号')
    from read_tools import dispatch
    if not ids and RECENT.search(text) and re.search('申请|贷款|一笔',text) and re.search(
            '审批记录|审批意见|风险评估记录|还款计划|交易明细|还款记录|跟进记录|核准金额|剩余本金|放款金额|下次还款|还款明细',text):
        if re.search('今天|昨日|昨天|本月|上月|上周|本周|今年|去年|大于|小于|超过|高于|低于|最高|最低',text):
            return result('请先按申请编号指定记录，暂不支持这个组合条件。','clarify'),ref
        latest=recent(text,get)
        if not latest['ref']:return latest,ref
        follow=dispatch(re.sub('最新|最近|最后一|刚刚|新提交|新申请|新的一笔','',text),latest['ref'],get,0,page)
        if follow:
            if follow.get('ref'):follow['window']=latest['window']
            return follow,latest['ref']
    extra=dispatch(text,ref,get,customer,page)
    if extra:return extra,ref
    if POLICY.search(text):return None,ref
    if re.search('还款金额|还了多少|放款金额|已还金额|利息多少|利率多少|还款日期|下次还款时间|核准金额|审批金额',text):
        return result('该问题涉及合同或还款记录，请打开申请详情核对实际账务。申请金额不能代替这些数值。','clarify'),ref
    if not ids and (RECENT.search(text) and re.search('申请|贷款|一笔|几笔|[一二三四五两0-9]笔|待办|待复核|待初审|待补件',text) or LIST.search(text) and re.search('贷款申请|申请清单|申请列表|待初审|待复核|待补件',text)) and not re.search('月报|周报|日报|趋势|统计|制度|操作日志|还款记录|交易|流水记录',text):
        if re.search('今天|昨日|昨天|本月|上月|上周|本周|今年|去年|大于|小于|超过|高于|低于|最高|最低',text):
            return result('最近申请目前可按状态筛选，暂不支持这个日期或金额条件。请在申请审批中核对。','clarify'),ref
        found=recent(text,get)
        if not found['ref'] or not SPECIAL.search(text):return found,ref
        ref=found['ref']
    if PROFILE.search(text) and not SPECIAL.search(text):
        if not ref:
            return result('请先指定一笔申请，或从清单中选择一笔，例如“第二笔的客户档案”。','clarify'),ref
        return profile(get,ref),ref
    if ref and re.search('缺什么|缺哪些|还缺|少什么|少哪些|补什么|补哪些',text) and not re.search('风险|核查|合同|调查|流水|起草|审查',text):
        missing=get('cases/'+ref)['details']['missing']
        answer='登记的缺件为'+'、'.join(missing)+'。' if missing else '当前未登记缺件，材料真实性仍需核实。'
        return result(ref+' '+answer,'materials',ref,[ref],{'申请':ref,'缺少材料':missing},['按权限读取申请缺件记录']),ref
    if ref and not SPECIAL.search(text) and FIELDS.search(text) and not re.search('统计|汇总|阈值|策略|回放|全部|所有|规则|如何计算',text):
        return single(text,get,ref),ref
    return None,ref
