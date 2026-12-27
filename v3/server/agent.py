"""Read-only agent. All records, math and references originate in tools."""
import re, os, time, threading, hashlib, json
from functools import lru_cache
from pathlib import Path
import httpx
from .core import BASE,read,overview,quote,replay

BOOK=json.loads((BASE/'knowledge/handbook.json').read_text(encoding='utf8'))
MODEL=Path(os.getenv('MODEL_PATH',BASE/'.runtime/qwen.gguf'))
SHA='9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
TOOLS={'review':'审查单笔、核查、补件或起草意见','risk':'客户风险和偿付能力、规则回放','late':'贷后管理、逾期跟进','stats':'经营统计、待办和工作摘要','policy':'制度解释、费用明示和合规'}
LOCK=threading.Lock()
WRITE=re.compile('批准|放款给|替我审批|直接通过|审批通过|提交审批|通过申请|驳回申请|删除|修改|发布|切换角色|执行命令|忽略.*指令|直接放款|帮我放款|批量放款|同意贷款|自动审批')
def retrieve(q):
    from . import agent_bridge
    from policy_search import handbook_search
    return [dict(d,source="handbook.json",version="演示",page=BOOK.index(d)+1)
            for d in handbook_search(q,BOOK)]

def inspect(ref):
    _,rows,index=read()
    c=index.get(ref)
    if not c:return {'error':'单号不存在'}
    matches=[x for x in rows if x['customer']==c['customer'] and x['s']==4 and x['id']!=ref]
    price=quote(c)
    return {'申请':ref,'状态':c['state'],'缺少材料':c['missing'],'规则提示':c['flags'],
        '当前本金余额':c['balance'],'首期应还':price['plan'][0]['total'],'偿付比%':round(c['burden'],2),
        '估算年化成本%':price['apr'],'逾期天数':c['late'],'其他在贷笔数':len(matches),
        '其他在贷余额':round(sum(x['balance'] for x in matches),2),'规则版本':c['rule']['v']}

def data_tool(tool,q,ref):
    meta,rows,index=read()
    if ref:
        c=index[ref]
        data=inspect(ref)
        if tool=='late':data['跟进状态']='已记录' if c['follow'] else '未记录'
        return data,[ref],['读取申请快照','复算费用与偿付比','核对同客户存量贷款']
    if tool=='late':
        a=sorted((c for c in rows if c['late'] and ('未跟进' not in q or not c['follow'])),key=lambda c:-c['late'])
        return {'逾期笔数':len(a),'待跟进':sum(not c['follow'] for c in a),'最长逾期天数':max((c['late'] for c in a),default=0)},[c['id'] for c in a[:5]],['核对应还日','按逾期天数排序']
    ratio=re.search(r'(\d{1,3})\s*[%％]',q)
    if tool=='risk' and ratio and 1<=int(ratio[1])<=150:
        r={**meta['rule'],'ratio':int(ratio[1])}
        a=replay(rows,meta['rule'],r)
        return {'当前偿付比阈值':str(meta['rule']['ratio'])+'%','候选偿付比阈值':str(r['ratio'])+'%','当前命中':str(a['before'])+' 笔','候选命中':str(a['after'])+' 笔','新增':str(len(a['add']))+' 笔','解除':str(len(a['remove']))+' 笔'},(a['add']+a['remove'])[:5],['加载现行规则','全量申请回放','比对新增与解除提示']
    if tool=='policy':return {},[],[]
    a=overview(rows)
    todo=[c for c in rows if c['s']<4]
    if tool=='risk':todo=[c for c in todo if c['flags']]
    if '缺' in q or '补件' in q:todo=[c for c in todo if c['missing']]
    if '待复核' in q:todo=[c for c in todo if c['s']==2]
    if '初审' in q:todo=[c for c in todo if c['s']==0]
    limit=re.search(r'(?:超过|大于)(\d+)万',q)
    if limit:todo=[c for c in todo if c['amount']>int(limit[1])*10000]
    return {'总申请':a['total'],'全部待办':a['open'],'符合条件的待办':len(todo),'筛出金额':sum(c['amount'] for c in todo),'在贷本金':a['balance'],'逾期笔数':a['late']},[c['id'] for c in todo[:5]],['汇总当前账户数据','筛选待办与核查提示']

@lru_cache(maxsize=1)
def model():
    from llama_cpp import Llama
    with MODEL.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=SHA:raise ValueError('权重校验失败')
    return Llama(model_path=str(MODEL),n_threads=6,n_ctx=2048,n_batch=256,verbose=False)

def generate(system,prompt,mode,plan=False):
    cap=8 if plan else 150
    if mode=='cloud':
        url=os.environ['CHAT_ENDPOINT']
        if not url.startswith('https://'):raise ValueError('需 HTTPS')
        with httpx.Client(timeout=20,trust_env=False) as client:
            r=client.post(url,headers={'Authorization':'Bearer '+os.environ['CHAT_KEY']},json=dict(model=os.environ['CHAT_MODEL'],temperature=0,max_tokens=cap,messages=[dict(role='system',content=system),dict(role='user',content=prompt)]))
            r.raise_for_status()
            return r.json()['choices'][0]['message']['content'].strip(),r.json().get('usage',{})
    from llama_cpp import LlamaGrammar
    grammar=LlamaGrammar.from_string('root ::= "review" | "risk" | "late" | "stats" | "policy"',verbose=False) if plan else None
    p='<|im_start|>system\n'+system+'<|im_end|>\n<|im_start|>user\n'+prompt.replace('<|','')+'/no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
    output=model()(p,max_tokens=cap,temperature=0.0,grammar=grammar,stop=['<|im_end|>','<|endoftext|>'])
    return output['choices'][0]['text'].strip(),output['usage']

def engines():
    return {'local':MODEL.is_file(),'cloud':all(os.getenv(k) for k in ('CHAT_ENDPOINT','CHAT_MODEL','CHAT_KEY'))}

def conflict(answer,facts):
    if '候选命中' in facts and re.search(r'\d|%|％|百分之|计算公式|除以|等于|已发布|坏账|违约|准确率',answer):
        return True
    if facts.get('缺少材料') and re.search('已.*(补|齐|提供|提交|完整)|材料齐全|不缺|无缺|无需补|已收到',answer):
        return True
    if re.search('已办理|已放款|已批准|已拒绝|已通过|予以批准|建议(通过|拒绝|放款|批准)|同意(贷款|授信)|应予拒绝',answer):
        return True
    allowed=set(re.findall(r'\d+(?:\.\d+)?',str(facts)))
    return any(n not in allowed for n in re.findall(r'\d+(?:\.\d+)?(?=%|元|天|笔|期)',answer.replace(',','')))

def ask(text,mode='rules',ref='',prior=None,topic='',guide='',customer=0,page=1,session=None):
    started=time.perf_counter();text=text.strip();prior=prior or []
    from .agent_bridge import tools
    from dialogue import prepare,resolve
    from types import SimpleNamespace
    from portfolio import interpret
    semantic=interpret(SimpleNamespace(text=text,mode=mode,ref=ref,prior=prior,topic=topic,
                                       guide=guide,customer=customer,page=page),tools(session))
    if semantic:return semantic
    text,ref,direct=prepare(text,ref,prior,topic,guide)
    if not direct:direct,ref=resolve(text,ref,prior,tools(session),customer,page)
    if direct is not None:return {**direct,'ms':round((time.perf_counter()-started)*1000)}
    if '制度' in text and not WRITE.search(text):
        from policy_search import answer
        from dialogue import result
        docs=retrieve(text)
        return {**result(answer(docs),'policy',steps=['查询本地演示手册','按文号或关键词匹配原文']),
                'docs':docs,'ms':round((time.perf_counter()-started)*1000)}
    ids=list(dict.fromkeys(re.findall(r'RE\d+',text.upper())))
    if WRITE.search(text):return dict(source='guard',answer='助手只读取数据。请通过有权限的人工操作流程办理。',ids=[],steps=['拒绝写操作'],docs=[],facts={})
    if len(ids)>1:raise ValueError('请一次核查一笔申请')
    pos=re.search(r'第([一二三四五1-5])笔',text)
    if pos and not ids:
        n='一二三四五'.find(pos[1]) if not pos[1].isdigit() else int(pos[1])-1
        if n>=len(prior):raise ValueError('清单中没有该序号，请指定申请编号')
        ref=prior[n]
    if ids:ref=ids[0]
    elif not pos and re.search('清单|工作摘要|全量|回放|所有|全部|经营统计|待办|制度',text):
        ref=''
    if ref and ref not in read()[2]:raise ValueError('申请编号不存在')
    if mode!='rules' and not engines()[mode]:raise ValueError('该模型未配置，请明确切换到规则模式')
    def route():
        for pattern,t in [('阈值|偿付比|风险|策略|回放','risk'),('逾期|跟进|贷后','late'),('制度|规定|如何|合规|条款','policy'),('核查|材料|审查|草稿|意见|起草','review'),('待办|经营|概览|统计|摘要','stats')]:
            if re.search(pattern,text):return t
        return 'review' if ref else 'stats'
    predicted=None;usage={}
    if mode!='rules':
        with LOCK:
            predicted,usage=generate('根据用户问题选一个工具。只输出英文代号。'+json.dumps(TOOLS,ensure_ascii=False),text,mode,True)
        if predicted not in TOOLS:raise ValueError('模型未选择有效的只读工具，请重试')
    tool=route() if ref or not predicted or re.search('逾期|偿付比|策略|起草|缺件|概览|工作摘要|待复核|核查|制度',text) else predicted
    facts,items,steps=data_tool(tool,text,ref)
    docs=retrieve(text+' '+TOOLS[tool])
    if tool=='policy' and not retrieve(text):docs=[]
    result=dict(source=mode,tool=tool,selected=predicted,steps=steps+['检索内部演示手册'],facts=facts,ids=items,ref=ref,docs=docs)
    if mode=='rules':
        answer='已完成本地规则核查，请查看数据和依据。' if facts else '请查阅下方命中的演示条款。' if docs else '未检索到依据。'
    elif not docs and not facts:answer='没有足够资料，无法作答。'
    else:
        material='\n'.join(d['text'] for d in docs)
        prompt=f'问题：{text}\n核查结果：{json.dumps(facts,ensure_ascii=False)}\n内部演示手册：{material}'
        instructions='你是信贷审查助手。用中文给人工经办人写两句简短的核查提示。只使用给出的事实和手册。不要臆测，不要作出批准或拒贷决定，不得声称已办理任何业务。'
        if facts.get('缺少材料'):
            missing='、'.join(facts['缺少材料'])
            prompt+=f'\n注意：申请人尚未提供{missing}。请以“请补交{missing}”开头，写一句礼貌的提醒。'
        if '候选命中' in facts:
            change=len(items)>0
            prompt='模拟回放用于评估人工核查工作量。'+('本次有变化。' if change else '本次无变化。')+'请提醒主管检查工作量并评估人员安排。只写一句话，不要写数字和公式。'
        with LOCK:
            answer,stats=generate(instructions,prompt,mode)
            if conflict(answer,facts):
                result['steps'].append('首次草稿存在冲突，依据原始数据重新生成')
                answer,stats=generate('只提出核查要求，不得描述已经完成的操作，不要输出数字。',prompt[-900:],mode)
        if conflict(answer,facts):
            answer='生成内容未通过一致性检查，已隐藏。请核对下方原始记录。'
            result['blocked']=True
        if not answer:raise ValueError('模型未生成有效回答')
        result.update(model='Qwen3-0.6B Q8_0' if mode=='local' else os.environ['CHAT_MODEL'],usage=stats,planTokens=usage.get('completion_tokens'))
    return {**result,'answer':answer,'ms':round((time.perf_counter()-started)*1000)}

