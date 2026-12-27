from tests.test_dialogue import client,ask

def test_policy(client):
    for q,expected in [('客户没有提供银行进出账记录怎么办','OPS-01'),('偿付比怎么算','OPS-06'),('审贷分开是什么意思','OPS-03'),('逾期如何跟进','OPS-05'),('依据呢','OPS-01')]:
        answer=ask(client,q,ref='RE260145',topic='materials',mode='local')
        assert answer['tool']=='policy' and expected in answer['answer'],answer
        assert not answer['ref']
    exact=ask(client,'查看原文',topic='policy',guide='OPS-04')
    assert len(exact['docs'])==1 and exact['docs'][0]['id']=='OPS-04'
    assert not ask(client,'ops-99 补件制度')['docs']
    assert not ask(client,'火星天气制度')['docs']
