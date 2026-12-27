/** Map the older contract into the same view models. Never simulate missing remote actions. */
import {data,call,config,current,refresh,record,key,type D} from './admin/store'
const num=(v:any)=>Number(String(v??0).replaceAll(',',''))||0
const states=['待初审','待补件','待复核','待签约','还款中','已结清','已驳回']
const toState:Record<string,number>={'待处理':0,'待审核':0,'已放款':4,'已发放':4,'pending':0}
function adaptProduct(p:D){
 const methods=Array.isArray(p.repaymentMethods)?p.repaymentMethods:String(p.repaymentMethods||'').split(/[、,，]/)
 return {id:p.id,name:p.name,code:p.code,rate:num(p.annualRate),fee:0,limit:num(p.maxAmount)/10000,
  method:methods[0],methods,category:p.category,minAmount:p.minAmount,minTerm:p.minTerm,maxTerm:p.maxTerm,minAge:p.minAge,maxAge:p.maxAge,
  sellingPoints:Array.isArray(p.sellingPoints)?p.sellingPoints.join('\n'):p.sellingPoints,description:p.description,
  on:p.status==='销售中',upcoming:p.status==='即将上线'}
}
function user(u:D){
 const scores=['1','2','3'].map(i=>u['EXT_SOURCE_'+i]==null?null:Number(u['EXT_SOURCE_'+i]))
 const avg=scores.every(x=>x!=null)?scores.reduce<number>((a,b)=>a+Number(b),0)/3:null
 return {id:u.id,code:u.user_id,name:u.name,city:u.city,occupation:u.OCCUPATION_TYPE,shop:u.ORGANIZATION_TYPE,
 birth:u.BIRTH_DATE,employed:u.EMPLOYED_DATE,scores:avg===null?[]:scores,level:avg===null?'':avg<data.settings.riskWarningThreshold?'C':avg<.6?'B':'A',
 riskAction:u.riskAction,records:data.logs.filter(a=>a.kind==='风控'&&a.target===String(u.id)).map(a=>({...a.detail,actor:a.user,at:a.time})),
 count:0,active:0,total:0}
}
let rows:D[]=[],products:D[]=[],customers:D[]=[]
async function workspace(){
 await refresh()
 products=data.products.map(adaptProduct);customers=data.users.map(user)
 rows=data.loans.map(a=>{
  const person=customers.find(u=>String(u.id)===String(a.userId)||a.userCode&&u.code===a.userCode)||{name:a.name}
  const product=products.find(p=>a.productId?String(a.productId)===String(p.id):p.name===a.product)||{name:a.product}
  const s=toState[a.status]??states.indexOf(a.status)
  person.count++;person.total+=num(a.amount);if(s===4)person.active++
  const logs=a.logs||a.processLogs||(a.approval?[a.approval]:[])
  return {id:a.id,person,product,customer:person.id,s,state:a.status,amount:num(a.approval?.approvedAmount??a.amount),requested:num(a.amount),created:Date.parse(a.time),start:Date.parse(a.approval?.handledAt),
    owner:a.operator||'—',flags:person.level==='C'?['客户风险预警']:[],missing:a.approval?.supplementText?[a.approval.supplementText]:[],
    logs:logs.map((x:D)=>[x.handledAt||x.time,a.id,x.operator,x.action,x.remark||x.note,x.supplementText,x.rejectReason])}
 })
 const work=rows.filter(c=>c.s>=0&&c.s<4)
 const trend:Record<string,number[]>={}
 const end=Math.max(...rows.map(c=>c.created||0))||Date.now()
 for(let i=13;i>=0;i--){
  const d=new Date(end-i*86400000).toLocaleDateString('sv-SE')
  const r=rows.filter(a=>new Date(a.created).toLocaleDateString('sv-SE')===d)
  trend[d]=[r.length,r.filter(a=>a.s>=3&&a.s<=5).length]
 }
 return {products,customers,states,settings:{...data.settings,announcement:localStorage.getItem(key('announcement'))||''},revision:0,
 stats:{total:rows.length,open:work.length,stages:states.map((_,i)=>rows.filter(a=>a.s===i).length),trend,amount:work.reduce((n,r)=>n+r.amount,0)},
 roles:['管理员'],staff:[current.value?.name],handbook:[],defaults:{}}
}
export async function legacyApi(route:string,body?:D):Promise<D>{
 const [path,query]=route.split('?'),params=new URLSearchParams(query)
 if(path==='session')return {role:0,actor:current.value?.userName,engines:{}}
 if(path==='workspace')return workspace()
 const size=data.settings.defaultPageSize||10,start=(num(params.get('page'))-1)*size
 const q=params.get('q')||'',stage=params.get('stage'),pid=params.get('product')==='0'?'':params.get('product'),cat=params.get('category'),uid=params.get('person')
 if(path==='analysis')return {rows:rows.filter(a=>!pid||String(a.product.id)===pid).map(a=>({...a,product:a.product.id,requested:a.requested}))}
 if(path==='cases'&&!body){
 const list=rows.filter(a=>(!pid||String(a.product.id)===pid)&&(!cat||a.product.category===cat)&&(!uid||uid==='0'||String(a.customer)===uid)
 &&[a.id,a.person.name,a.product.name].join(' ').includes(q)
 &&(stage==='all'||stage===String(a.s)||stage==='open'&&a.s>=0&&a.s<4||stage==='post'&&[4,5].includes(a.s)||stage==='flag'&&a.flags.length))
 return {total:list.length,rows:list.slice(start,start+size)}
 }
 if(path==='logs'){
 const l=data.logs.map(x=>[x.time,x.target,x.user,x.kind,JSON.stringify(x.detail)]).filter(x=>x.join('').includes(q))
 return {total:l.length,rows:l.slice(start,start+size)}
 }
 if(path.startsWith('cases/')){
 const id=path.split('/')[1]
 if(!body)return rows.find(a=>String(a.id)===decodeURIComponent(id))!
 throw Error('此接口不支持双岗流转')
 }
 if(path.startsWith('products/'))return adaptProduct(await call('/loan/'+path))
 if(path.startsWith('customers/')){
 const u=await call('/user/'+path.split('/')[1])
 return {...user(u),history:u.history}
 }
 if(!body)throw Error('后端不支持此查询')
 if(path==='approval'){
 const {id,...payload}=body
 await call('/loan/applications/'+encodeURIComponent(id)+'/approval','POST',payload)
 record('审批',String(id),payload);return {id}
 }
 if(path==='manage'){
 if(body.customer){
 const {customer,...payload}=body
 await call('/user/'+encodeURIComponent(customer)+'/risk-action','POST',payload)
 record('风控',String(customer),payload)
 }else if(body.scores){
 const u=body
 await call('/user/data-input','POST',{name:u.name,ORGANIZATION_TYPE:u.shop,OCCUPATION_TYPE:u.occupation,BIRTH_DATE:u.birth,EMPLOYED_DATE:u.employed,EXT_SOURCE_1:u.scores[0],EXT_SOURCE_2:u.scores[1],EXT_SOURCE_3:u.scores[2]})
 record('新增客户',u.name,'提交档案')
 }else{
 const {announcement,...settings}=body
 await call('/settings','PUT',settings);localStorage.setItem(key('announcement'),announcement||'')
 record('设置','settings',settings)
 }
 return {}
 }
 if(path==='config'){
 const v=body,id=v.id?'/'+encodeURIComponent(v.id):''
 const status=v.on?'销售中':v.upcoming?'即将上线':'已下架'
 if(id&&v.statusOnly)await call('/loan/products'+id+'/status','PATCH',{status})
 else{
 const {name,category,minAmount,minTerm,maxTerm,minAge,maxAge,sellingPoints,description}=v
 await call('/loan/products'+id,id?'PUT':'POST',{name,category,minAmount,minTerm,maxTerm,minAge,maxAge,sellingPoints,description,
 annualRate:v.rate,maxAmount:Math.round(v.limit*10000),repaymentMethods:v.methods?.includes(v.method)?v.methods:[v.method],...id?{}:{status}})
 }
 record('产品',v.name,status)
 return {}
 }
 throw Error('该后端没有此操作接口')
}
