from server.core import init
from server.agent import ask,conflict
init()
assert conflict('确认经营流水已补齐',{'缺少材料':['经营流水']})
for text in ('请核查 RE260145，起草补件提示','列出逾期未跟进清单','月偿付比调整到45%的影响','工作摘要','如何理解复核制度？'):
    a=ask(text,'local')
    assert a['usage']['completion_tokens']>0 and a['planTokens']>0
    print(text,a['selected'],a['tool'],a['usage'],a['answer'],a.get('blocked',False))
