from plan_model import requested,candidates,select,local
for text in ['查询最新一笔申请的客户档案、审批记录和还款计划','同时查产品列表和系统设置','查询当前风控策略、策略列表并回放版本1','核查 RE260145 的材料和风险分析']:
    opts=candidates(text,requested(text))
    selected,usage=select(local,opts,text)
    print(text,opts,selected,usage)
    assert selected and usage['completion_tokens']>0
