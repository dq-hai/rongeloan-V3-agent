# Standalone v1 contract fixture. Not loaded by the application.
from server.operations import *
router=APIRouter(prefix='/local/v1')
@router.get('/settings')
def settings(uid=Depends(auth)):
    with core.connect() as db: return ok(get(db,'settings'))

@router.put('/settings')
def save_settings(body:dict,uid=Depends(auth)):
    require(isinstance(body.get('approvalEnabled'),bool) and body.get('defaultPageSize') in (5,10,20,50)
            and isinstance(body.get('riskWarningThreshold'),(int,float)) and 0<=body['riskWarningThreshold']<=1)
    with core.connect(True) as db:
        put(db,'settings',body)
        audit(db,uid,'设置','settings',body)
    return ok(body)

def page_of(rows,page,size):
    i=max(0,page-1)*size
    return ok(dict(list=rows[i:i+size],total=len(rows)))

@router.get('/user/list')
def users(page:int=1,pageSize:int=50,uid=Depends(auth)):
    with core.connect() as db: return page_of(get(db,'users'),page,pageSize)

@router.post('/user/data-input')
def customer(body:dict,uid=Depends(auth)):
    with core.connect(True) as db:
        rows=get(db,'users')
        require(body.get('name','').strip() and all(isinstance(body.get('EXT_SOURCE_'+i),(int,float)) and 0<=body['EXT_SOURCE_'+i]<=1 for i in '123'))
        key=str(max(int(x['id']) for x in rows)+1)
        item={**body,'id':key,'user_id':'local_'+key}
        put(db,'users',[item,*rows])
        audit(db,uid,'用户录入',key,item['name'])
    return ok(item)

@router.get('/user/{key}')
def profile(key:str,uid=Depends(auth)):
    with core.connect() as db:
        rows=get(db,'users')
        u=next((v for v in rows if v.get('user_id')==key),None) or find(rows,key)
        u['history']=[a for a in get(db,'applications') if str(a['userId'])==str(u['id'])]
        return ok(u)

@router.post('/user/{key}/risk-action')
def risk(key:str,body:dict,uid=Depends(auth)):
    require(body.get('action')=='解除标记' or body.get('action') in external('catalog')['actions'] and body.get('note','').strip(),'请填写风控原因')
    with core.connect(True) as db:
        rows=get(db,'users')
        u=find(rows,key)
        u['riskAction']='' if body['action']=='解除标记' else body['action']
        put(db,'users',rows)
        audit(db,uid,'风控',key,body)
    return ok(body)

@router.get('/loan/applications')
def loans(page:int=1,pageSize:int=50,status:str='',keyword:str='',product:str='',uid=Depends(auth)):
    with core.connect() as db:
        rows=[a for a in get(db,'applications') if (not status or a['status']==status)
              and (not product or product==a['product']) and keyword in a['name']+a['id']+a['product']]
        return page_of(rows,page,pageSize)

@router.post('/loan/apply')
def application(body:dict,uid=Depends(auth)):
    with core.connect(True) as db:
        user=find(get(db,'users'),body.get('userId'))
        product=find(get(db,'products'),body.get('productId'))
        require(product['status']=='销售中' and isinstance(body.get('amount'),(float,int))
                and product['minAmount']<=body['amount']<=product['maxAmount']
                and type(body.get('period')) is int and product['minTerm']<=body['period']<=product['maxTerm'],
                '请核对产品状态、申请金额和期限')
        cid='APL-'+secrets.token_hex(6).upper()
        a=dict(id=cid,userId=user['id'],userCode=user['user_id'],name=user['name'],product=product['name'],
               productId=product['id'],amount=body['amount'],term=body['period'],status='待处理',time=stamp())
        put(db,'applications',[a,*get(db,'applications')])
        audit(db,uid,'新增申请',cid,product['name'])
    return ok({'apply_id':cid,'status_text':a['status']})

@router.post('/loan/applications/{key}/approval')
def approve(key:str,body:dict,uid=Depends(auth)):
    action=body.get('action')
    with core.connect(True) as db:
        require(get(db,'settings')['approvalEnabled'],'审批已关闭',403)
        rows=get(db,'applications')
        a=find(rows,key)
        require(a['status'] in ['待处理','待补件','待审核'],'此申请已处理',409)
        if action=='已放款':
            require(isinstance(body.get('approvedAmount'),(float,int)) and 0<body['approvedAmount']<=float(str(a['amount']).replace(',',''))
                and type(body.get('loanTerm')) is int and 1<=body['loanTerm']<=360)
        elif action=='待补件': require(body.get('supplementText','').strip(),'请说明缺少的材料')
        elif action=='已驳回': require(body.get('rejectReason'),'请填写拒绝原因')
        else: raise HTTPException(422,'未知审批动作')
        a['status']=action
        a['approval']={**body,'handledAt':stamp(),'operator':uid}
        a.setdefault('logs',[]).append(a['approval'])
        put(db,'applications',rows)
        audit(db,uid,'审批',key,body)
    return ok(a)

@router.get('/loan/products')
def products(uid=Depends(auth)):
    with core.connect() as db: return ok({'list':get(db,'products')})

@router.get('/loan/products/{key}')
def product(key:str,uid=Depends(auth)):
    with core.connect() as db: return ok(find(get(db,'products'),key))

@router.post('/loan/products')
@router.put('/loan/products/{key}')
@router.patch('/loan/products/{key}/status')
def save_product(body:dict,request:Request,key:str='',uid=Depends(auth)):
    cfg=external('catalog')
    with core.connect(True) as db:
        rows=get(db,'products')
        if request.method=='POST':
            pid=max((int(x['id']) for x in rows),default=0)+1
            while any(l['target']==str(pid) and l['kind']=='删除产品' for l in get(db,'logs')): pid+=1
            item=dict(id=pid,code='PRD-'+str(pid))
            rows.append(item)
        else: item=find(rows,key)
        if request.method=='PATCH':
            require(body.get('status') in cfg['statuses'])
            item['status']=body['status']
        else:
            require(body.get('name','').strip() and not any(p is not item and p['name']==body['name'] for p in rows),'产品重名或名称为空')
            require(all(isinstance(body.get(k),(int,float)) for k in ('minAmount','maxAmount','minTerm','maxTerm','minAge','maxAge','annualRate')))
            require(0<=body['minAmount']<=body['maxAmount'] and 0<=body['minTerm']<=body['maxTerm']
                    and 0<=body['minAge']<=body['maxAge']<=120 and 0<=body['annualRate']<=100 and body.get('repaymentMethods'))
            if item.get('name') and item['name']!=body['name']:
                loans=get(db,'applications')
                for loan in loans:
                    if loan['product']==item['name']:loan['productId']=item['id']
                put(db,'applications',loans)
            item.update({k:v for k,v in body.items() if k not in ['id','code','status']})
            item.setdefault('status',body.get('status','销售中'))
            require(item['status'] in cfg['statuses'])
        item['updatedAt']=stamp()
        put(db,'products',rows)
        audit(db,uid,'产品',item['id'],item['name']+' · '+item['status'])
    return ok(item)

@router.delete('/loan/products/{key}')
def remove_product(key:str,uid=Depends(auth)):
    with core.connect(True) as db:
        rows=get(db,'products')
        p=find(rows,key)
        require(not any(a['product']==p['name'] or a.get('productId')==p['id'] for a in get(db,'applications')),'有关联申请，请改为下架',409)
        rows.remove(p)
        put(db,'products',rows)
        audit(db,uid,'删除产品',key,p['name'])
    return ok(True)
