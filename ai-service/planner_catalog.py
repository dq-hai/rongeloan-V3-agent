"""The planner selects symbolic names only. No model output is a URL or a query parameter."""
from dataclasses import dataclass
from urllib.parse import parse_qsl,urlsplit,urlencode
import re,time
from uuid import UUID

@dataclass(frozen=True)
class Tool:
    label:str
    path:str
    hint:str
    params:str=''
    requires:str=''

TOOLS={
 'me':Tool('当前员工','identity/me','我是谁|我的部门|个人账号|当前员工|当前账号|我的身份'),
 'recent':Tool('最近申请','desk/recent','最新|最近.{0,3}笔|新提交|刚提交','stage'),
 'case':Tool('申请详情','cases/{case}','申请详情|审批|申请金额|缺件|缺少|申请信息|申请状态|申请进度|核准|用途|风险分析|偿付|风险提示|借款金额|风险情况|还款能力',requires='case'),
 'person':Tool('客户档案','customers/{id}','客户资料|申请人|借款人|客户信息|客户档案|职业|所在城市|客户详情|联系人|联系方式|档案变更|资产|负债总额|谁申请|客户是谁|个人信息',requires='customer'),
 'files':Tool('材料核查','customers/{id}/materials/{file}','材料|附件|合同核查|银行流水|证件|缺件',requires='case'),
 'money':Tool('还款账务','finance/{case}','账务|账本|余额|本金|未还|已还|还款|对账|放款记录|交易|欠款|欠多少|还了多少|还清|实际放款|结清',requires='case'),
 'due':Tool('贷后提醒','collections','贷后提醒|催收列表|跟进清单|逾期清单|逾期名单|哪些逾期|待催收','page'),
 'summary':Tool('经营统计','reports/summary','月报|周报|日报|趋势|经营|申请总数|工作摘要|待办数量|汇总统计'),
 'people':Tool('查找客户','customers','搜索客户|客户清单|客户列表|客户姓名|查找客户|客户编号|按姓名|查询客户|客户名单','q page'),
 'history':Tool('申请清单','desk','贷款记录|借款记录|他的贷款|名下贷款|历史申请|工作台|所有申请|全部申请|历史贷款|历次贷款|以往贷款|贷款历史','customerId offset size'),
 'products':Tool('产品列表','products','产品清单|在售|产品列表|哪些产品|全部产品|所有产品|产品目录|贷款产品'),
 'product':Tool('产品详情','products/{id}','产品详情|产品编号|产品\\s*\\d+|利率|产品信息|准入|产品期限|产品额度|增信费','version','product'),
 'active':Tool('生效策略','risk/active','当前策略|生效策略|现行策略|当前风控|生效的策略|风控策略|生效的风控|现行风控'),
 'versions':Tool('策略列表','risk/strategies','策略列表|策略版本|历史策略|历次策略|策略历史|所有策略'),
 'replay':Tool('策略回放','risk/strategies/{version}/replay','回放|策略重放',requires='version'),
 'risk':Tool('风险评估记录','risk/cases/{case}','风险评估记录|历史风险|风险历史|历次风险|评估历史|风险变化|风评记录',requires='case'),
 'alerts':Tool('风险预警','risk/alerts','风险预警|风控预警|风险告警|风控告警','page'),
 'actions':Tool('风险处理','risk/customers/{id}','风险处理|客户风险记录|风控记录|风险操作',requires='customer'),
 'notes':Tool('跟进记录','collections/{case}','跟进记录|催收记录|催收历史|跟进历史|跟进明细|贷后记录|联系记录',requires='case'),
 'logs':Tool('操作日志','desk/logs','操作日志|查询日志|查日志|操作记录|请求日志','q requestId page size'),
 'receipt':Tool('请求回执','receipts/{request}','回执|请求结果',requires='request'),
 'settings':Tool('系统设置','settings','系统设置|审批开关|系统配置|系统公告|工作台设置|审批是否开启'),
 'mine':Tool('个人日志','identity/logs','我的操作|我的日志|个人日志|个人操作'),
 'audit':Tool('审计日志','audit','审计日志|审计记录','requestId offset'),
 'staff':Tool('员工列表','staff','员工列表|员工名单|员工清单|人员名单','offset'),
 'roles':Tool('部门权限','staff/options','部门列表|角色权限|岗位权限|权限列表|角色列表')
}
LABELS={v.label:k for k,v in TOOLS.items()}
PATTERNS={'case':r'RE[a-fA-F0-9]{5,40}','id':r'[1-9]\d{0,15}','file':r'[0-9a-fA-F-]{36}',
          'version':r'[1-9]\d{0,8}','request':r'[a-zA-Z0-9_-]{1,80}'}
STAGES={'ALL','OPEN','INITIAL','REVIEW','SUPPLEMENT','ACTIVE','SETTLED','REJECTED','CONTRACT','DRAFT'}

def check_path(tool,path):
    spec=TOOLS[tool]
    u=urlsplit(path)
    if u.scheme or u.netloc or u.fragment or u.path.startswith('/') or u.geturl()!=path:
        raise ValueError('不允许的接口')
    pattern=re.sub(r'\{(\w+)\}',lambda m:PATTERNS[m[1]],spec.path)
    if not re.fullmatch(pattern,u.path,re.ASCII):raise ValueError('接口或编号不匹配')
    if tool=='files':UUID(u.path.rsplit('/',1)[1])
    pairs=parse_qsl(u.query,keep_blank_values=True,strict_parsing=True,errors='strict')
    if len(dict(pairs))!=len(pairs) or urlencode(pairs)!=u.query:raise ValueError('无效查询参数')
    for k,v in pairs:
        if k not in spec.params.split():raise ValueError('未知参数')
        if k=='q':ok=len(v)<=80 and (not v or v.isprintable())
        elif k=='stage':ok=v in STAGES
        elif k=='requestId':ok=not v or re.fullmatch(PATTERNS['request'],v)
        else:
            lo,hi={'size':(1,100),'offset':(0,9999900),'page':(1,99999),'customerId':(0,9007199254740991),
                   'version':(1,999999999)}[k]
            ok=bool(re.fullmatch('[0-9]{1,16}',v)) and lo<=int(v)<=hi
        if not ok:raise ValueError('参数超出范围')

class StopPlan(Exception):pass

class Reader:
    """Request-local memoization. Never return raw response objects to the model."""
    def __init__(self,get,deadline):
        self.get=get
        self.deadline=deadline
        self.cache={}
        self.calls=[]
        self.allowed=set()

    def record(self,tool,path,fetch):
        if tool not in self.allowed:raise ValueError('工具未获本步授权')
        check_path(tool,path)
        if path in self.cache:return self.cache[path]
        if len(self.calls)>=18 or time.monotonic()>self.deadline:raise StopPlan('已达执行预算，剩余任务未执行')
        started=time.monotonic()
        row=dict(name=TOOLS[tool].label,path=TOOLS[tool].path,status='失败')
        self.calls.append(row)
        try:
            value=fetch()
            row['status']='完成'
            if tool!='files':self.cache[path]=value
            return value
        finally:row['ms']=round((time.monotonic()-started)*1000)

    def __call__(self,path):
        clean=path.split('?')[0]
        for key in self.allowed:
            if key=='files':continue
            if re.fullmatch(re.sub(r'\{\w+\}','[^/]+',TOOLS[key].path),clean):
                if clean=='desk/recent' and key!='recent':continue
                return self.record(key,path,lambda:self.get(path))
        raise ValueError('未登记的只读操作')

    def attachment(self,cid,item):
        path=f"customers/{int(cid)}/materials/{item['id']}"
        return self.record('files',path,lambda:self.get.attachment(cid,item))
