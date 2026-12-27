import {access,authorized,current,logoutExpired} from './admin/store'
import {routed} from './network'
import type {RecordData as D} from './api'
import {watch} from 'vue'

const roles=['INITIAL','REVIEW','POST','PRODUCT','ACCOUNT','RISK','FINANCE','ADMIN','MANAGER','AUDIT']
const labels=['初审专员','复核主管','贷后专员','产品经理','客户经理','风控专员','财务专员','系统管理员','业务管理员','审计人员']
const states=['初审','待补件','待复核','待签约或放款','还款中','已结清','已驳回','草稿','已撤销']
const stages:D={INITIAL:0,SUPPLEMENT:1,REVIEW:2,CONTRACT:3,FUNDING:3,ACTIVE:4,SETTLED:5,REJECTED:6,DRAFT:7,WITHDRAWN:8}
const role=()=>roles.indexOf(current.value?.roles?.[0])
let desk:D={},rows:D[]=[],policy:D={},revision=0
watch(current,()=>{desk={};rows=[];policy={};revision++},{flush:'sync'})

export async function send(path:string,body?:any,method=body===undefined?'GET':'POST'):Promise<any>{
 const user=current.value,token=await authorized()
 const file=body instanceof FormData
 const safe=method==='GET'||['quote','ask','ocr','risk/preview'].includes(path)
 const headers={Authorization:'Bearer '+token,'X-Request-ID':crypto.randomUUID(),...file||body==null?{}:{'Content-Type':'application/json'}}
 try{
  const r=await routed('/'+path,{method,headers,credentials:'omit',body:file?body:JSON.stringify(body)},safe,['ask','ocr'].includes(path)?90000:10000)
  if(!user||current.value!==user)throw Error('账号已切换，请重新读取')
  return r
 }catch(e:any){
  if(e.status===401&&token===access()&&!['ask','ocr'].includes(path))logoutExpired()
  if(['ask','agent/check','agent/actions'].includes(path)&&e instanceof Error)e.message+=' · 请求编号 '+headers['X-Request-ID']
  throw e
 }
}
function product(p:D,id:number,method?:string){
 return {...p,id,method:method||p.methods[0],v:p.version,on:p.active,limit:p.maxAmount/10000}
}
function profile(c:D,threshold:number){
 const scores=c.profile.scores||[]
 const mean=scores.reduce((a:number,b:number)=>a+b,0)/scores.length
 return {...c.profile,...c,count:0,active:0,level:!scores.length?'':c.frozen||mean<threshold?'C':c.watch||mean<.6?'B':'A'}
}
function row(l:D,people:Map<number,D>,today:string){
 const person=people.get(l.customer_id)??{name:'客户 #'+l.customer_id}
 const s=stages[l.state]
 if(person.id){person.count++;if(s===4)person.active++}
 const late=l.due?Math.max(0,(Date.parse(today)-Date.parse(l.due))/86400000):0
 return {...l,s,person,late,code:l.state,state:s===3?(l.state==='CONTRACT'?'待签约':'待放款'):states[s],
  requested:l.amount,amount:l.approved_amount??l.amount,term:l.approved_term??l.term_months,
  requestedAmount:l.approved_amount?l.amount:null,requestedTerm:l.term_months,
  product:product(l.terms,l.product_id,l.repayment_method),flags:Array(l.hits||0).fill('核查提示'),
  start:l.startTime,balance:l.balance||0,urgent:s===4&&(late>0||l.next_contact&&l.next_contact<=today||l.promised_on&&l.promised_on<=today)}
}
function statistics(list:D[],today:string){
 const trend:D={},counts=states.map(()=>0)
 for(let i=89;i>=0;i--)trend[new Date(Date.parse(today)-i*86400000).toISOString().slice(0,10)]=[0,0]
 let amount=0,balance=0,late=0,todo=0,open=0
 for(const l of list){
  counts[l.s]++
  if(l.s<4){open++;amount+=l.requested}
  balance+=l.balance
  if(l.late)late++
  if(l.urgent)todo++
  const day=new Date(l.created+28800000).toISOString().slice(0,10)
  if(trend[day]){trend[day][0]++;if([3,4,5].includes(l.s))trend[day][1]++}
 }
 return {trend,stages:counts,total:list.length,open,amount,balance,late,todo}
}
async function workspace(){
 const n=++revision
 const [defaults,settings,products,active]=await Promise.all([
  fetch(new URL('../data/online.json?no-inline',import.meta.url)).then(r=>r.json()),send('settings'),send('products'),
  role()===5?send('risk/active'):Promise.resolve({version:0,rules:[]})])
 const people=new Map<number,D>(),cases=new Map<string,D>()
 let today=''
 for(let offset=0;;offset+=200){
  const page=await send('desk?offset='+offset)
  today=page.today
  for(const c of page.customers)people.set(c.id,profile(c,settings.riskWarningThreshold??defaults.settings.riskWarningThreshold))
  for(const l of page.cases)cases.set(l.id,l)
  if(Math.max(page.customers.length,page.cases.length)<200)break
 }
 if(n!==revision)throw Error('工作区已变更，请重新读取')
 rows=Array.from(cases.values(),l=>row(l,people,today))
 policy=active
 const rule:D={...defaults.rule,v:active.version}
 for(const r of active.rules){
  const key=defaults.rules.find((x:D)=>x.code===r.code)?.key
  if(key)rule[key]=r.threshold/(key==='limit'?10000:1)
 }
 desk={revision:n,defaults,settings:{...defaults.settings,...settings},rule,states,stats:statistics(rows,today),
  customers:[...people.values()],products:products.map((x:D)=>({...product(x.product,x.id),code:x.code}))}
 return desk
}
function select(q:URLSearchParams,analysis=false){
 const stage=q.get('stage'),pid=Number(q.get('product')),uid=Number(q.get('person')),category=q.get('category')
 const list=rows.filter(x=>(!pid||x.product_id===pid)&&(!uid||x.customer_id===uid)&&(!category||category===x.product.category)
  &&[x.id,x.product.name,x.person.name,x.person.code,x.owner,x.state].join(' ').includes(q.get('q')||'')
  &&(!stage||stage==='all'||stage===String(x.s)||stage==='open'&&x.s<4||stage==='flag'&&(x.flags.length||x.missing.length)
    ||stage==='post'&&[4,5].includes(x.s)||stage==='late'&&x.late||stage==='urgent'&&x.urgent))
 const size=desk.settings.defaultPageSize,start=(Number(q.get('page')||1)-1)*size
 return {total:list.length,rows:analysis?list:list.slice(start,start+size)}
}
function quote({amount,term,product:{rate,fee,method}}:D){
 return send('quote',{amount,term,product:{rate,fee,method}})
}
async function detail(id:string){
 const l=rows.find(x=>x.id===id)
 if(!l)throw Error('当前工作区无此申请，请刷新')
 const [info,f]=await Promise.all([send('cases/'+id),send('finance/'+id)])
 if(info.version!==l.version)throw Error('申请已变更，请刷新数据')
 const costs=await quote(l)
 const left=(p:D)=>Math.round((p.principal+p.interest-p.paid_principal-p.paid_interest)*100)/100
 const paid=f.plan.filter((v:D)=>!left(v)).length
 if(f.plan.length)costs.plan=f.plan.map((v:D,i:number)=>({...costs.plan[i],due:v.due_date}))
 const risk=info.risk[0],burden=(costs.plan[0].total+info.details.debt)*100/info.details.income
 const recent=[...f.ledger].filter(r=>r.kind==='REPAY'&&!f.ledger.some((v:D)=>v.reversed_id===r.id)).sort((a,b)=>b.id-a.id)[0]
 const next=f.plan.find((v:D)=>left(v)>0)
 const history=[2,8].includes(role())?await send('collections/'+id):[]
 return {...info.details,...l,paid,quote:costs,finance:f,reverseId:recent?.id,next:next?left(next):0,history,
  rule:{v:risk?.version??0},burden:risk?.facts?.BURDEN_PCT??burden,flags:risk?.hits.map((h:D)=>h.rule.reason)||[],
  logs:info.events.map((e:D)=>[e.created_at,id,e.actor_id,e.action,e.note])}
}

function rules(input:D){
 const map=new Map<string,D>(policy.rules.map((r:D)=>[r.code,r]))
 for(const {key,...base} of desk.defaults.rules){
  map.set(base.code,{...base,...map.get(base.code),threshold:input[key]*(key==='limit'?10000:1)})
 }
 return [...map.values()]
}
async function configure(x:D){
 if(x.ratio!=null){
  const draft=await send('risk/strategies',rules(x))
  return send('risk/strategies/'+draft.id+'/publish',{previous:policy.version,confirm:true})
 }
 const {name,rate,fee,minAmount,minTerm,maxTerm,minAge,maxAge,category,sellingPoints,description,upcoming}=x
 return send(x.id?'products/'+x.id:'products',{name,rate,fee,minAmount,maxAmount:Math.round(x.limit*1000000)/100,
  minTerm,maxTerm,minAge,maxAge,category,sellingPoints,description,upcoming,active:x.on,
  version:x.id?x.version:0,methods:x.methods?.includes(x.method)?x.methods:[x.method]},x.id?'PUT':'POST')
}
function manage(x:D){
 if(x.remove)return send('products/'+x.remove+'?version='+desk.products.find((p:D)=>p.id===x.remove).version,undefined,'DELETE')
 if('approvalEnabled' in x)return send('settings',{...x,version:desk.settings.version},'PUT')
 if(x.action)return send('risk/customers/'+x.customer,{action:x.action,note:x.note,version:x.version,evaluationId:x.evaluationId})
 return send('customers',x)
}
async function event(id:string,x:D){
 const {action,version,confirm,note,assignee,amount,nextContact,promisedOn,taskVersion,reverseId}=x
 if(action==='申请放款')return send('finance/'+id+'/request',{version,confirm,note})
 const ops:D={'复核放款':'disburse','整期还款':'repay','部分还款':'repay','结清':'settle','冲正':'reverse'}
 if(ops[action])return send('finance/'+id+'/'+ops[action],{version,confirm,reference:crypto.randomUUID(),amount,reverseId})
 if(['登记跟进','分派跟进'].includes(action))return send('collections/'+id,{note,assignee,version:taskVersion||0,nextContact,promisedOn:promisedOn||null})
 if(action==='重新核查'){await send('risk/cases/'+id+'/evaluate',{});return {id}}
 if(action==='补齐'&&x.file){
  const fd=new FormData();fd.append('file',x.file)
  await send('customers/'+x.customer+'/materials?caseId='+id,fd)
 }
 const {approvedAmount,loanTerm,supplementText,rejectReason}=x
 return send('cases/'+id+'/events',{action,version,note,assignee,confirm,approvedAmount,loanTerm,supplementText,rejectReason})
}
export async function onlineApi(input:string,x:D):Promise<D>{
 const [path,query]=input.split('?'),q=new URLSearchParams(query)
 if(path==='session'){
  current.value!.role=labels[role()]
  return {role:role(),actor:current.value!.name,engines:{requestModel:true}}
 }
 if(path==='workspace')return workspace()
 if(path==='analysis'||path==='cases'&&!x)return select(q,path==='analysis')
 if(path==='cases')return send(path,{...x,method:x.method||desk.products.find((p:D)=>p.id===x.product).method})
 if(path.startsWith('cases/'))return x?event(path.split('/')[1],x):detail(path.slice(6))
 if(path.startsWith('customers/')){
  const v=await send(path)
  const records=role()===5?(await send('risk/'+path)).map((r:D)=>({...r,at:r.created_at,actor:r.actor_id})):[]
  return {...v.profile,...v,records}
 }
 if(path==='logs'){
  const query=q.get('q')||''
  if(query.startsWith('#')&&query.length>1){q.set('requestId',query.slice(1));q.set('q','')}
  q.set('size',String(desk.settings.defaultPageSize))
  const r=await send('desk/logs?'+q)
  return {...r,rows:r.rows.map((l:D)=>[l.time,l.target_id,l.actor_id,l.action,l.result+' · '+l.request_id])}
 }
 if(path==='quote')return quote(x)
 if(path==='config')return configure(x)
 if(path==='manage')return manage(x)
 if(path==='replay'){
  const r=await send('risk/preview',rules(x))
  if(r.previous!==policy.version)throw Error('策略已变更，请刷新')
  const {added,removed,kept,neither}=r.groups
  return {before:removed.length+kept.length,after:added.length+kept.length,add:added,remove:removed,total:added.length+removed.length+kept.length+neither.length}
 }
 if(['ask','ocr','agent/check','agent/actions'].includes(path))return send(path,x)
 throw Error('未支持的接口 '+path)
}
