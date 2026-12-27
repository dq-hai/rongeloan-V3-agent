"""Constrain local inference to symbolic tool names. The LLM cannot provide paths or identifiers."""
from planner_catalog import TOOLS,LABELS
import json,re

def infer(choices,prompt,limit=8):
    from llama_cpp import LlamaGrammar
    options=' | '.join(json.dumps(TOOLS[t].label,ensure_ascii=False) for t in choices)
    grammar='root ::= tool'+(' ("," tool){0,'+str(limit-1)+'}' if limit>1 else '')+'\ntool ::= '+options+'\n'
    question=('<|im_start|>system\n你是只读信贷查询规划员。从候选中挑出回答问题所需的工具，按调用顺序输出名称，英文逗号分隔，不要重复。'
              '<|im_end|>\n<|im_start|>user\n'+prompt.replace('<|','')+'/no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')
    return question,LlamaGrammar.from_string(grammar,verbose=False)

def run(model,lock,choices,prompt,limit=8):
    question,grammar=infer(choices,prompt,limit)
    if not lock.acquire(timeout=4):raise TimeoutError('模型繁忙')
    try:
        out=model()(question,grammar=grammar,max_tokens=72 if limit>1 else 16,temperature=0,
                    stop=['<|im_end|>','<|endoftext|>'])
        return out['choices'][0]['text'].strip(),out['usage']
    finally:lock.release()

def local(choices,prompt,limit):
    from models import llm,_lock
    return run(llm,_lock,choices,prompt,limit)

def select(infer_fn,choices,question,observation=''):
    single=bool(observation)
    labels='、'.join(TOOLS[k].label for k in choices)
    task='根据当前结果决定下一步。只选一个尚待执行的工具。' if single else '规划查询步骤，覆盖问题的每个部分。'
    prompt=f'{task}\n问题：{question}\n{observation}\n可选工具：{labels}\n输出：'
    value,usage=infer_fn(choices,prompt,1 if single else 8)
    items=value.split(',')
    if len(items)>(1 if single else 8) or any(LABELS.get(i) not in choices for i in items):
        raise ValueError('非法规划输出')
    return list(dict.fromkeys(LABELS[i] for i in items)),usage

def requested(text):
    hits=[k for k,t in TOOLS.items() if re.search(t.hint,text,re.I)]
    if 'people' in hits and 'person' in hits and re.search('查询客户(?:档案|信息|资料|详情)',text) and not re.search('客户清单|客户列表|客户编号|客户名单',text):
        hits.remove('people')
    if 'mine' in hits and 'logs' in hits and '操作日志' not in text:hits.remove('logs')
    if 'settings' in hits and 'case' in hits and not re.search('申请|审批记录',text):hits.remove('case')
    if '产品' in text and 'product' not in hits and 'products' not in hits:hits.append('products')
    if re.search('风险|风控',text) and not set(hits)&{'active','risk','alerts','actions','versions','replay'}:hits.append('case')
    return list(dict.fromkeys(hits))

def enabled(mode,text):
    if mode=='planner':return True
    if mode!='local' or re.search('政策|手册|查看原文|依据呢|起草|调查报告|综合调查|综合核查|尽职调查|信贷调查|授信调查|制度|条款',text):return False
    return bool(re.search('自主规划|组合查询|多步查询',text) or
                (len(requested(text))>=2 and re.search('然后|同时|再查|并且|以及|和|与|、|并|，|再看|对比|还要',text)))

def candidates(text,hits):
    # Scope privileged tools to explicitly relevant subject areas, never to arbitrary model output.
    options=list(hits)
    if re.search(r'申请|贷款|借款|客户|这个人|综合|这笔|RE[a-f0-9]{5,40}',text,re.I):
        options+=['case','person','money']
    if re.search('综合核查|贷前调查|尽职调查|综合调查|全面核查|调查报告',text):
        options+=['files']
    if re.search('产品|费率|定价',text):options+=['products','product']
    if re.search('经营|业务概况|工作情况|工作台|业务量|统计',text):options+=['summary','history']
    if re.search('贷后|逾期|催收',text):options+=['due','notes','money']
    if re.search('策略',text):options+=['active','versions']
    if re.search('日志|操作历史',text):options+=['logs','mine']
    if re.search('材料|证件|缺件',text):options+=['files','case']
    return list(dict.fromkeys(options)) or ['case','person','money','summary','products']
