<script setup lang="ts">
import {computed,ref,watch,onMounted,onUnmounted,onErrorCaptured} from 'vue'
import {LayoutDashboard,Files,Users,ShieldCheck,Boxes,Calculator,SlidersHorizontal,History,Sparkles,Plus,Search,X,ChevronRight,ArrowUpRight,Clock3,Wallet,ClipboardList,Landmark,ScanLine,Download,Menu,BookOpen,RefreshCw,Settings2,UserCircle} from 'lucide-vue-next'
import Agent from './Agent.vue'
import Trend from './Trend.vue'
import Settings from './admin/Settings.vue'
import Insights from './Insights.vue'
import ProductFields from './ProductFields.vue'
import {config,current,logout,excel} from './admin/store'
import {server,legacy,openNetwork,remote} from './network'
import {api,error,report,stamp,money,exportCSV,type RecordData as D} from './api'
const menu=['信贷工作台','申请审批','客户档案','贷后管理','产品中心','成本试算','策略实验室','材料识别','操作日志']
const icons=[LayoutDashboard,Files,Users,ShieldCheck,Boxes,Calculator,SlidersHorizontal,ScanLine,History]
const colors=['#129e89','#efaf51','#7789df','#57b1d0']
const docs=['经营流水','用途凭证','经营资质']
const page=ref(0),p=ref(1),stage=ref('open'),q=ref(''),person=ref(0),pending=ref(false),drawer=ref(''),mobile=ref(false)
const lab=ref<D>(),session=ref<D>(),result=ref<D>({total:0,rows:[]}),form=ref<D>({}),c=ref<D>(),agent=ref<InstanceType<typeof Agent>>()
const op=ref(''),note=ref(''),confirm=ref(false),notice=ref(''),calc=ref<D>(),rule=ref<D>({}),diff=ref<D>(),lines=ref<D[]>([]),scanning=ref(false),img=ref('')
const caption=['按业务状态查看待办与存量贷款','受理申请、核对材料、复核与模拟签约','查看客户关联的申请记录','核对逾期、登记跟进和模拟还款','新版本只对新申请生效','按等月距现金流估算，金额单位为元','对同一批样本回放两套提示规则',remote.value?'图片将上传到所选后端，仅使用虚构样本':'RapidOCR · 本地识别，仅上传虚构样本','查看模拟业务变更与助手查询']
const old=legacy()
const selected=ref<D>({}),original=ref<D>(),analytics=ref(false),risk=ref(''),productId=ref(''),category=ref(''),productState=ref('')
const size=computed(()=>lab.value?.settings?.defaultPageSize||10)
const cfg=computed(()=>config.value!)
const terms=ref<D>({}),pricing=ref<D>({})
const manager=computed(()=>old||role.value===3)
const settingsEditor=computed(()=>server.value?role.value===7:manager.value)
const riskOfficer=computed(()=>server.value?role.value===5:old||role.value===1||role.value===2)
const customerEditor=computed(()=>server.value?role.value===4:old||role.value===0)
const mean=(u:D)=>u.scores?.length?(u.scores.reduce((a:number,b:number)=>a+b,0)/3).toFixed(3):'—'
const role=computed(()=>session.value?.role)
const stats=computed(()=>lab.value!.stats)
const kpis=computed(()=>{
 const s=stats.value
 if(old)return [['待办申请',s.open,'笔','需核实申请',ClipboardList,'open'],['待办金额',money(s.amount/10000),'万元','未完成申请',Wallet,'open'],['存量贷款',s.stages[4],'笔','查看记录',Landmark,'4'],['信用预警',lab.value!.customers.filter((u:D)=>u.level==='C').length,'人','打开客户档案',Clock3,'risk']] as const
 return [['待办申请',s.open,'笔',s.stages[2]+' 笔待复核',ClipboardList,'open'],['待办申请金额',money(s.amount/10000),'万元','含初审、补件、复核和签约',Wallet,'open'],['在贷本金',money(s.balance/10000),'万元',s.stages[4]+' 笔还款中',Landmark,'4'],['逾期待跟进',s.todo,'笔','共 '+s.late+' 笔逾期',Clock3,'urgent']] as const
})
const tabs=computed(()=>old&&page.value===3?{'post':'全部贷款','4':'还款中','5':'已结清'}:page.value===3?{'post':'全部贷款','4':'还款中','late':'逾期','urgent':'待跟进','5':'已结清'}:{open:'待办',all:'全部',...Object.fromEntries(lab.value!.states.map((s:string,i:number)=>[String(i),s])),flag:'需核查'})
const clients=computed<D[]>(()=>lab.value?.customers.filter((v:D)=>(!risk.value||risk.value===v.level)&&[v.name,v.code,v.shop,v.city,v.occupation].join(' ').includes(q.value))||[])
const products=computed<D[]>(()=>lab.value?.products.filter((v:D)=>(!productState.value||(v.on?'在售':v.upcoming?'即将上线':'已停售')===productState.value)&&[v.name,v.category].join(' ').includes(q.value))||[])
const actions=computed<string[]>(()=>{if(!c.value)return []
 if(server.value){
 const x=c.value
 const queue:D={
  0:{INITIAL:['补件','提交复核','流水核验']},
  1:{INITIAL:['分派'],REVIEW:['分派','退回','驳回','复核通过'],CONTRACT:['申请放款']},
  2:{ACTIVE:['登记跟进']},
  4:{DRAFT:['提交','撤销'],INITIAL:['撤销'],SUPPLEMENT:['补齐','撤销']},
  6:{FUNDING:['复核放款'],ACTIVE:['整期还款','部分还款','结清'],SETTLED:[]},
  8:{ACTIVE:['分派跟进']}
 }
 if(!lab.value?.settings.approvalEnabled&&[0,1].includes(role.value)&&x.s<3)return []
 if(role.value===5&&x.s<7&&lab.value?.rule.v)return ['重新核查']
 return [...(queue[role.value]?.[x.code]||[]),...(role.value===6&&x.reverseId?['冲正']:[])]
 }
 if(old)return lab.value?.settings.approvalEnabled&&[0,1].includes(c.value.s)?['要求补件','驳回','提交放款决定']:[]
 if(lab.value?.settings?.approvalEnabled===false&&c.value.s<4)return []
 const a=[['补件','提交复核','流水核验'],['补齐'],['退回','驳回','复核通过'],['模拟签约放款'],['登记跟进','整期还款'],[],[]][c.value.s]
 return [...(role.value===1&&c.value.s<4?['分派']:[]),...([0,0,1,1,2][c.value.s]===role.value?a:[])]
})
const mobileQuery=window.matchMedia('(max-width:640px)')
const narrow=ref(mobileQuery.matches)
const resize=()=>{narrow.value=mobileQuery.matches}
mobileQuery.addEventListener('change',resize)
onUnmounted(()=>{mobileQuery.removeEventListener('change',resize);clearInterval(countdown);clearTimeout(delay);clearTimeout(clock)})
let seq=0,delay:number,clock:number
function toast(v:string){notice.value=v;clearTimeout(clock);clock=window.setTimeout(()=>notice.value='',3000)}
async function load(){
 const n=++seq
 if(![0,1,3,8].includes(page.value))return
 try{
 const data=await api((page.value===8?'logs':'cases')+'?'+new URLSearchParams({q:q.value,stage:stage.value,page:String(p.value),person:String(person.value),product:productId.value||"0",category:category.value}))
 if(n===seq)result.value=data
 }catch(e){if(n===seq)report(e)}
}
function search(){p.value=1;seq++;clearTimeout(delay);delay=window.setTimeout(load,160)}
async function refresh(){
 const next=await api('workspace')
 lab.value={...next,settings:next.settings??{...cfg.value.settings,defaultPageSize:10}}
 if(old)return load()
 rule.value={...next.rule};delete rule.value.v
 if(page.value===6)await compare()
 await load()
}
async function login(r=0){
 try{
 session.value=await api('session?role='+r,{})
 agent.value?.reset()
 await refresh()
 }catch(e){report(e)}
}
async function go(i:number,status='',uid:any=0,pid=''){
 if(server.value&&i===6&&role.value!==5)return toast('需要风控专员权限')
 if(server.value&&i===7&&[3,6,7,9].includes(role.value))return toast('需要客户档案读取权限')
 if(server.value&&i===5&&!lab.value!.products.length)return toast('请先由产品经理创建产品')
 if(old&&[5,6,7].includes(i)){toast('当前后端不支持此功能');return}
 risk.value=category.value=productState.value='';productId.value=pid
 ++seq;clearTimeout(delay);result.value={total:0,rows:[]}
 mobile.value=false;drawer.value='';page.value=i;person.value=uid;stage.value=status||(i===3?'post':i===1?'all':'open');p.value=1;q.value=''
 if(i===5){pricing.value={...lab.value!.defaults?.quote,product:{...lab.value!.products[0]}};calc.value=undefined;await price()}
 if(i===6)await compare()
 await load();window.scrollTo(0,0)
}
function applyForm(){
 const v=lab.value!.products.find((v:D)=>v.on)
 if(!v)return toast('需先上架产品')
 form.value={...lab.value!.defaults?.apply,customer:lab.value!.customers[0]?.id,product:v.id,missing:[],consent:false}
 drawer.value='新增申请'
}
function productForm(v?:D,copy=false){
 original.value=v&&!copy?v:undefined
 form.value=v?{...v}:{id:0,name:'',...lab.value!.defaults?.product}
 if(copy){form.value.id=0;form.value.name+=' 副本';delete form.value.code}
 delete form.value.v;drawer.value='产品配置'
}
let countdown=0
const seconds=ref(0)
async function customer(u:D){
 if(!u?.id)return toast('没有关联客户')
 selected.value=old||server.value?{...u,...await api('customers/'+encodeURIComponent(u.id))}:lab.value!.customers.find((x:D)=>x.id===u.id)
 drawer.value='客户详情'
}
async function showProduct(v:D,edit=false){
 selected.value=old?{...v,...await api('products/'+encodeURIComponent(v.id))}:v
 if(edit)productForm(selected.value)
 else drawer.value='产品详情'
}
function settings(){const {approvalEnabled,riskWarningThreshold,defaultPageSize,announcement}=lab.value!.settings;form.value={approvalEnabled,riskWarningThreshold,defaultPageSize,announcement};drawer.value='系统设置'}
function riskForm(u:D){selected.value=u;form.value={customer:u.id,...server.value?{version:u.version}:{},action:'',note:''};drawer.value='风控操作'}
function addClient(){form.value={name:'',city:'',shop:'',occupation:'',scores:[]};drawer.value='新增客户'}
function downloadProduct(){
 const v=selected.value
 exportCSV(v.name+' 产品报告',[['名称','分类','年利率 %','最低额度（元）','上限（万元）','最低期限','最高期限','还款方式','卖点','说明'],[v.name,v.category,v.rate,v.minAmount,v.limit,v.minTerm,v.maxTerm,v.method,v.sellingPoints,v.description]])
}
async function share(){await navigator.clipboard.writeText(location.origin+location.pathname+'#product/'+encodeURIComponent(selected.value.id));toast('链接已复制')}
function print(){window.print()}
async function saveDirect(v:D,remove=false){
 if(!window.confirm(remove?'删除该产品？':v.on?'确认下架此产品？':'确认启用此产品？'))return
 const body=remove?{remove:v.id}:old?{...v,statusOnly:true,on:!v.on,upcoming:false}:{...strip(v),on:!v.on,upcoming:false}
 await save(remove?'manage':'config',body)
}
async function save(path:string,body:D){
 if(pending.value)return
 pending.value=true
 try{
 const dest=['manage','config'].includes(path)?path+'?revision='+lab.value!.revision:path
 const out=await api(dest,body)
 drawer.value='';agent.value?.reset();p.value=1;await refresh()
 toast(remote.value?'后端已确认操作':'模拟操作已记录')
 if(path==='cases'||path.endsWith('/events')||path==='approval')await detail(out.id)
 }catch(e){report(e)}finally{pending.value=false}
}
async function detail(id:string){
 c.value=await api('cases/'+encodeURIComponent(id));drawer.value='申请详情';op.value='';note.value='';confirm.value=false
}
function choose(a:string){
 terms.value={approvedAmount:c.value!.amount,loanTerm:c.value!.term||'',rejectReason:'',supplementText:''};clearInterval(countdown);op.value=a;confirm.value=false;note.value=a==='分派'?lab.value!.defaults?.owners?.[0]||'':'';seconds.value=0
 if(server.value){
 const x=c.value!
 const extra:D={}
 if(['复核放款','整期还款','结清'].includes(a))extra.amount=a==='复核放款'?x.amount:a==='结清'?x.finance.outstanding:x.next
 if(a==='冲正')extra.reverseId=x.reverseId
 terms.value.extra=extra
 }
 if(a==='模拟签约放款'||a==='申请放款'){
 seconds.value=5
 countdown=window.setInterval(()=>{if(!document.hidden)seconds.value--;if(!seconds.value)clearInterval(countdown)},1000)
 }
}
async function submit(){
 if(pending.value)return
 const type=drawer.value
 if(['新增客户','风控操作','系统设置'].includes(type))return save('manage',form.value)
 if(type==='新增申请')return save('cases',form.value)
 if(type==='申请详情'){
  const item=c.value!,a=op.value
  const body:D={}
  if(['复核通过','提交放款决定'].includes(a))Object.assign(body,{approvedAmount:terms.value.approvedAmount,loanTerm:terms.value.loanTerm})
  if(a==='驳回')body.rejectReason=terms.value.rejectReason
  if(['补件','要求补件'].includes(a))body.supplementText=terms.value.supplementText
  if(server.value)Object.assign(body,{...terms.value.extra,taskVersion:item.taskVersion,customer:item.customer_id})
  if(old){
   if(!window.confirm('确认向后端提交「'+a+'」？'))return
   return save('approval',{...body,id:item.id,remark:note.value,action:a==='要求补件'?'待补件':a==='驳回'?'已驳回':'已放款'})
  }
  return save('cases/'+item.id+'/events',{...body,action:a,note:note.value,version:item.version,confirm:confirm.value})
 }
 if(type==='产品配置'){
  const v=form.value
  if(v.minAmount>v.limit*10000||v.minTerm>v.maxTerm||v.minAge>v.maxAge)return toast('请核对额度、期限及年龄上下限')
 }
 return save('config',type==='发布规则'?rule.value:form.value)
}
async function compare(){
 const key=JSON.stringify(rule.value)
 const result=await api('replay',rule.value)
 if(key===JSON.stringify(rule.value))diff.value=result
}
function strip(v:D){const o={...v};delete o.v;return o}
async function price(){
 const key=JSON.stringify(pricing.value)
 const result=await api('quote',{...pricing.value,product:strip(pricing.value.product)})
 if(key===JSON.stringify(pricing.value))calc.value=result
}
async function scan(e:Event){
 const file=(e.target as HTMLInputElement).files?.[0]
 if(!file)return
 if(img.value)URL.revokeObjectURL(img.value)
 img.value=URL.createObjectURL(file);lines.value=[];scanning.value=true
 const fd=new FormData();fd.append('file',file)
 try{lines.value=await api('ocr',fd) as D[]}finally{scanning.value=false}
}
async function parseCSV(e:Event){
 const f=(e.target as HTMLInputElement).files?.[0]
 if(!f||!c.value)return
 note.value=''
 if(f.size>100000)throw Error('仅接受 100 KB 以内的演示流水')
 const [header,...rows]=(await f.text()).trim().split(/\r?\n/)
 if(header!=='日期,流水号,收入,支出')throw Error('首行需为 日期,流水号,收入,支出')
 const seen=new Set(),months=new Map<string,number>()
 const start=new Date(c.value.created)
 const keys=[1,2,3].map(n=>new Date(Date.UTC(start.getFullYear(),start.getMonth()-n,1)).toISOString().slice(0,7))
 for(const row of rows){
 const [date,id,a,b,...other]=row.split(',')
 if(other.length||!id||seen.has(id)||!keys.includes(date.slice(0,7))||!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date||![a,b].every(v=>/^\d{1,9}(\.\d{1,2})?$/.test(v))||(+a>0)===(+b>0))throw Error('检查流水号、收支和月份 '+keys.join('、'))
 seen.add(id);months.set(date.slice(0,7),(months.get(date.slice(0,7))||0)+Math.round((+a-+b)*100))
 }
 if(months.size!==3)throw Error('缺少完整三个月的流水')
 const mean=[...months.values()].reduce((a,b)=>a+b,0)/300
 note.value='三个月 '+seen.size+' 笔，月均净流入 '+money(mean)+' 元，较申报收入差异 '+((mean/c.value.income-1)*100).toFixed(1)+'%。现金流与利润口径不同，需人工核实。'
}
function download(){
 if(page.value===8)return exportCSV('操作日志',[['时间','编号','操作人','操作','说明'],...result.value.rows.map((x:any[])=>[stamp(x[0]),...x.slice(1)])])
 exportCSV('申请清单',[['编号','产品','申请金额','状态','逾期天数'],...result.value.rows.map((x:D)=>[x.id,x.product.name,x.amount,x.state,x.late])])
}
watch(pricing,()=>{if(page.value===5)calc.value=undefined},{deep:true,flush:'sync'})
watch(rule,()=>{diff.value=undefined},{deep:true,flush:'sync'})
onErrorCaptured(e=>{report(e);return false})
onMounted(async()=>{
 await login()
 if(location.hash.startsWith('#product/')&&lab.value){
 const id=decodeURIComponent(location.hash.slice(9)),v=lab.value.products.find((u:D)=>String(u.id)===id)
 if(v){await go(4);await showProduct(v)}
 history.replaceState(null,'',location.pathname+location.search)
 }
})
</script>
<template>
<div v-if="lab&&session" class="shell">
<aside :class="{open:mobile}"><div class="brand"><span>◆</span> 融e贷 <em>3.0</em></div>
<template v-for="(name,i) in menu">
<small v-if="i===0||i===4||i===8">{{i===0?'业务运营':i===4?'产品与风控':'系统管理'}}</small>
<button :disabled="old&&[5,6,7].includes(i)" :title="old&&[5,6,7].includes(i)?'当前接口未提供该能力':name" :class="{active:i===page}"  @click="go(i)"><component :is="icons[i]"/>{{name}}<b v-if="i===1">{{stats.open}}</b></button>
</template>

<div class="push"></div><button v-if="!old&&!server" @click="drawer='演示手册'"><BookOpen/>演示手册</button>
</aside>
<div class="stage">
<header class="bar"><div class="flex"><button class="mobile" @click="mobile=!mobile"><Menu/></button><span class="sub">普惠信贷　/</span> {{menu[page]}}</div>
<div class="flex"><button v-if="!old" class="assist" aria-label="信贷助手" @click="agent?.open()"><Sparkles/> 信贷助手<b v-if="agent?.alerts.length" title="待核实的贷后提醒">{{agent.alerts.length}}</b></button><button class="netbtn" @click="openNetwork=true">{{remote?'后端':'本地'}}数据</button><button class="iconbtn" title="系统设置" @click="settings"><Settings2/></button><button class="iconbtn" :title="current?.userName||'个人账户'" aria-label="个人账户" @click="drawer='个人账户'"><UserCircle/></button><small v-if="server">{{current?.role}}</small><select v-else-if="!old" aria-label="切换岗位"  :value="role" @change="login(Number(($event.target as HTMLSelectElement).value))"><option v-for="(r,i) in lab.roles" :value="i">{{narrow?r:lab.staff[i]+' · '+r}}</option></select></div></header>
<main>
<section class="bar title"><div><h1>{{menu[page]}}</h1><p>{{caption[page]}}</p></div>
<div class="flex wrap"><button title="刷新数据"  @click="refresh"><RefreshCw/></button><button v-if="[1,3,8].includes(page)" @click="download"><Download/>导出本页</button>
<button class="primary" v-if="!old&&page<2&&customerEditor" @click="applyForm"><Plus/>新增申请</button>
<button v-if="!page" @click="analytics=!analytics">{{analytics?'收起分析':'经营分析'}}</button>
<button v-if="page===2" @click="excel(clients)">导出 Excel</button>
<button v-if="page===2&&customerEditor" class="primary" @click="addClient"><Plus/>新增客户</button>
<button class="primary" v-if="page===4&&manager"  @click="productForm()"><Plus/>新建产品</button></div></section>
<template v-if="page===0">
<div v-if="lab.settings?.announcement" class="guide">公告　{{lab.settings.announcement}}</div>
<section class="metrics"><button v-for="(k,i) in kpis" class="panel kpi" @click="k[5]==='risk'?(go(2),risk='C'):go(i<2?1:3,k[5])" ><div class="bar"><span>{{k[0]}}</span><component :is="k[4]"/></div><strong>{{k[1]}} <small>{{k[2]}}</small></strong><div class="bar"><small>{{k[3]}}</small><ArrowUpRight/></div></button></section>
<div class="bar wrap quick">
<div class="flex wrap"><button class="link" @click="go(2)">客户 {{lab.customers.length}} 人</button>
<button class="link" @click="go(2);risk='C'">信用预警 {{lab.customers.filter((u:D)=>u.level==='C').length}} 人</button>
<button class="link" @click="go(1,'1')">待补件 {{stats.stages[1]}} 笔</button>
<button class="link" @click="go(4)">在售产品 {{lab.products.filter((v:D)=>v.on).length}} 款</button></div>
<small>审批通过率 {{stats.stages.slice(3,7).reduce((n:number,x:number)=>n+x,0)?(100*stats.stages.slice(3,6).reduce((n:number,x:number)=>n+x,0)/stats.stages.slice(3,7).reduce((n:number,x:number)=>n+x,0)).toFixed(1)+'%':'—'}} · 已决申请</small></div>
<Insights v-if="analytics" :lab="lab" :key="lab.revision"/>
<section class="charts"><Trend :stats="stats"/><div class="panel"><div class="bar"><h2>待办分布</h2><button class="link" @click="go(1,'open')">全部待办 <ChevronRight/></button></div>
<div class="donut"><div><svg viewBox="0 0 100 100"><circle v-for="(color,i) in colors" cx="50" cy="50" r="41" fill="none" stroke-width="12" :stroke="color" pathLength="100" :stroke-dasharray="Math.max(0,stats.stages[i]/(stats.open||1)*100-.7)+' 100'" :stroke-dashoffset="-stats.stages.slice(0,i).reduce((a:number,b:number)=>a+b,0)/(stats.open||1)*100"/></svg><b>{{stats.open}}<small>待办总数</small></b></div>
<section><button v-for="(color,i) in colors" @click="go(1,String(i))"><i :style="{background:color}"/>{{lab.states[i]}} <b>{{stats.stages[i]}}</b><small>{{Math.round(stats.stages[i]/(stats.open||1)*100)}}%</small></button></section></div></div></section>
</template>
<p v-if="page===1&&lab.settings?.approvalEnabled===false" class="guide">审批流程已关闭，当前仅可查看申请</p>
<p v-if="old&&page===8">仅显示当前浏览器会话的操作记录</p>
<section class="panel" v-if="[0,1,2,3,8].includes(page)">
<div class="bar" v-if="!page"><h2>近期申请 <small>待处理</small></h2><button class="link" @click="go(1,'open')">进入审批 <ChevronRight/></button></div>
<div v-else><div class="flex wrap" v-if="[1,3].includes(page)"><button v-for="(t,k) in tabs" :class="{active:String(k)===stage}" @click="stage=String(k);p=1;load()">{{t}}</button></div>
<div class="flex tools wrap"><Search/><input type="search" :placeholder="server&&page===8?'关键字或 #请求编号':'输入关键字查询'" v-model.trim="q" @input="search"/><template v-if="[1,3].includes(page)">
<select v-model="productId" aria-label="筛选产品" @change="search"><option value="">全部产品</option><option v-for="v in lab.products" :value="String(v.id)">{{v.name}}</option></select>
<select v-model="category" aria-label="产品分类" @change="search"><option value="">全部分类</option><option v-for="t in cfg.categories">{{t}}</option></select>
<button @click="go(page)">重置</button><small v-if="person">已筛选关联客户</small></template>
<template v-if="page===2"><select v-model="risk" aria-label="风险等级" @change="p=1"><option value="">全部风险等级</option><option value="A">正常 A</option><option value="B">关注 B</option><option value="C">预警 C</option></select><button @click="go(2)">重置</button></template></div></div>
<div class="scroll"><table v-if="page===2"><thead><tr><th>客户 / 编号</th><th>商户 / 城市</th><th>职业</th><th>信用均值</th><th>申请 / 在贷</th><th>操作</th></tr></thead>
<tbody><tr v-for="u in clients.slice((p-1)*size,p*size)" :key="u.id">
<td><button class="link" @click="customer(u)">{{u.name}}</button><small>{{u.code}}</small></td><td>{{u.shop}}<small>{{u.city}}</small></td><td>{{u.occupation}}</td>
<td><span class="tag" :class="{s6:u.level==='C',s1:u.level==='B'}">{{mean(u)}} · {{u.level||'待核查'}}</span><small v-if="u.frozen">额度冻结</small></td>
<td>{{u.count}} / {{u.active}}</td><td><button class="link" @click="customer(u)">详情</button><button class="link" @click="go(1,'all',u.id)">申请历史 ›</button><button class="link" v-if="riskOfficer" @click="riskForm(u)">风控操作</button></td></tr></tbody></table>
<table v-else-if="page===8"><thead><tr><th v-for="t in ['时间','对象','操作人','动作','备注']">{{t}}</th></tr></thead><tbody><tr v-for="row in result.rows"><td v-for="(v,i) in row">{{i===0?stamp(v):v}}</td></tr></tbody></table>
<table v-else><thead><tr><th v-for="t in ['客户 / 编号','贷款产品',page===3&&!old?'剩余本金':'申请金额',page===3&&!old?'本期应还日':'核查提示','状态','经办人','操作']">{{t}}</th></tr></thead><tbody>
<tr v-for="x in result.rows.slice(0,page?size:6)" :key="x.id"><td><button class="link" @click="customer(x.person)">{{x.person.name}}</button><small>{{x.id}}</small></td><td>{{x.product.name}}</td><td><b>¥{{money(page===3&&!old?x.balance:x.amount)}}</b></td>
<td>{{page===3&&!old?x.due||'—':x.missing.length?'缺 '+x.missing.length+' 项材料':x.flags.length?x.flags.length+' 条提示':'无命中'}}</td><td><span class="tag" :class="'s'+(x.late?6:x.s)">{{x.late?'逾期 '+x.late+' 天':x.state}}</span></td><td>{{x.owner}}</td><td><button class="link" @click="detail(x.id)">查看 <ChevronRight/></button></td></tr></tbody></table></div>
<p v-if="!(page===2?clients.length:result.total)">暂无匹配记录</p><div class="pager" v-if="page">共 {{page===2?clients.length:result.total}} 条 <button :disabled="p<=1" @click="p--;load()">上一页</button>{{p}}<button :disabled="p*size>=(page===2?clients.length:result.total)" @click="p++;load()">下一页</button></div></section>
<template v-if="page===4">
<div class="flex wrap tools"><input type="search" placeholder="搜索产品或分类" v-model.trim="q"><select v-model="productState"><option value="">全部状态</option><option>在售</option><option>即将上线</option><option>已停售</option></select><small v-if="!manager">产品经理可编辑、复制及上下架</small></div>
<section class="cards"><div class="panel" v-for="v in products" :key="v.id"><div class="bar"><h2>{{v.name}}</h2><span class="tag" :class="{s1:!v.on}">{{v.on?'在售':v.upcoming?'即将上线':'已停售'}} {{v.v?'v'+v.v:''}}</span></div>
<h3>{{v.method}} · 上限 {{v.limit}} 万</h3><p>{{v.category}} · 年利率 {{v.rate}}%　{{old?'':'增信费率 '+v.fee+'%'}}</p>
<div class="flex wrap"><button @click="showProduct(v)">产品详情</button><template v-if="manager"><button @click="showProduct(v,true)">更新配置</button><button class="link" :disabled="pending" @click="saveDirect(v)">{{v.on?'下架':'上架'}}</button></template></div></div></section>
<p v-if="!products.length">暂无匹配产品</p></template>
<section class="panel" v-if="page===5">
<form class="grid" @submit.prevent="price">
<label>产品<select :value="pricing.product.id" @change="pricing.product={...lab.products.find((v:D)=>v.id===Number(($event.target as HTMLSelectElement).value))}"><option v-for="v in lab.products" :value="v.id">{{v.name}}</option></select></label>
<label>本金<input v-model.number="pricing.amount" type="number" min="1000" max="5000000" required/></label><label>期数<input v-model.number="pricing.term" type="number" min="1" max="60" required/></label>
<label>还款方式<select v-model="pricing.product.method"><option>等额本金</option><option>等额本息</option><option v-if="server">先息后本</option><option>到期一次性还本付息</option></select></label>
<label>名义年利率 %<input v-model.number="pricing.product.rate" type="number" step=".01" min="0" max="24" required/></label><label>增信费率 %<input v-model.number="pricing.product.fee" type="number" step=".01" min="0" max="5" required/></label><button class="primary">试算还款计划</button></form>
<template v-if="calc"><div class="guide">总利息 ¥{{money(calc.interest)}}　首日一次性增信费 ¥{{money(calc.fee)}}　估算年化综合成本 {{calc.apr}}%</div>
<button @click="exportCSV('还款计划',[['期次','本金','利息','应还','剩余本金'],...calc.plan.map((v:D)=>[v.period,v.principal,v.interest,v.total,v.left])])">导出还款计划</button>
<div class="scroll"><table><thead><tr><th>期次</th><th>本金</th><th>利息</th><th>应还</th><th>剩余本金</th></tr></thead><tbody><tr v-for="v in calc.plan"><td>{{v.period}}</td><td>{{v.principal}}</td><td>{{v.interest}}</td><td>{{v.total}}</td><td>{{v.left}}</td></tr></tbody></table></div></template></section>
<section v-if="page===6" class="panel"><div class="bar wrap"><h2>现行版本 v{{lab.rule.v}}</h2><button @click="settings">审批与信用预警设置</button></div>
<p>审批流程{{lab.settings?.approvalEnabled?'开启':'关闭'}}　信用预警线 {{lab.settings?.riskWarningThreshold}}　{{server?'保留现行策略的其他规则，以下三项作为工作台提示规则参与回放。':'下方仅回放偿付比、金额与经营月数规则。'}}</p><form class="grid" @submit.prevent="compare"><label>月偿付比达到 %<input type="number" min="1" max="150" v-model.number="rule.ratio" required/></label><label>申请金额达到（万元）<input type="number" min="1" max="500" v-model.number="rule.limit" required/></label><label>经营不足（月）<input type="number" min="0" max="120" v-model.number="rule.months" required/></label>
<button class="primary">执行回放</button></form><template v-if="diff"><div class="guide">样本 {{diff.total??stats.total}} 笔　当前命中 {{diff.before}} 笔　候选命中 {{diff.after}} 笔　新增 {{diff.add.length}} 笔　解除 {{diff.remove.length}} 笔</div>
<button v-if="server?role===5:role===3" @click="drawer='发布规则'">发布为新版本</button>
<div v-for="t in ['add','remove']"><h3>{{t==='add'?'新增提示':'解除提示'}}</h3><div class="flex wrap"><button v-for="id in diff[t]" @click="detail(id)">{{id}}</button></div></div></template></section>
<section v-if="page===7" class="panel"><h2>图片文字识别</h2><p>选择 JPG 或 PNG。小于 5 MB，{{remote?'由所选后端处理。':'仅在本机核对，不保存原图。'}}可使用 tests/example.png。</p>
<input type="file" accept="image/png,image/jpeg" :disabled="scanning" @change="scan"/><div class="ocr"><img v-if="img" :src="img"/><div><p v-if="scanning">{{remote?'后端识别中…':'本机识别中…'}}</p><p v-else-if="img&&!lines.length">没有识别到文字</p><div v-for="line in lines" class="fact"><input v-if="server" aria-label="校对文字" v-model="line.text"><span v-else>{{line.text}}</span><b>{{(line.confidence*100).toFixed(1)}}%</b></div><small v-if="lines.length">百分比为识别置信度，需人工核对。</small></div></div></section>
</main></div>
<div class="shade" :key="drawer" v-if="drawer" @click.self="drawer=''"><section class="drawer">
<div class="bar"><h2>{{drawer}}</h2><button title="关闭" @click="drawer=''"><X/></button></div>
<div v-if="drawer==='演示手册'"><div v-for="d in lab.handbook" class="guide"><b>{{d.id}} · {{d.title}}</b><p>{{d.text}}</p></div></div>
<template v-else-if="drawer==='个人账户'">
<Settings v-if="current"/><div class="guide" v-else><h3>当前为{{remote?'后端':'本地'}}演示会话</h3><p>当前操作身份　{{session.actor}}</p><button class="primary" @click="logout">登录或注册管理员账号</button></div>
</template>
<template v-else-if="drawer==='产品详情'">
<div class="printable">
<h1>{{selected.name}}</h1><p>{{selected.category}} · {{selected.on?'在售':selected.upcoming?'即将上线':'已停售'}}</p>
<div class="guide">{{selected.method}} · 年利率 {{selected.rate}}%<p>额度 {{money(selected.minAmount)}} 至 {{money(selected.limit*10000)}} 元　{{selected.minTerm}}–{{selected.maxTerm}} 个月</p><p>准入年龄 {{selected.minAge}}–{{selected.maxAge}} 周岁</p></div>
<h3>核心卖点</h3><p class="multiline">{{selected.sellingPoints||'尚未填写'}}</p><h3>产品说明</h3><p class="multiline">{{selected.description||'尚未填写'}}</p>
<Insights :lab="lab" :product="selected"/>
</div>
<div class="flex wrap tools"><button @click="go(1,'all',0,String(selected.id))">关联申请</button><button @click="share">复制链接</button><button @click="print">打印彩页</button><button @click="downloadProduct">导出报告</button>
<template v-if="manager"><button @click="productForm(selected)">编辑产品</button><button @click="productForm(selected,true)">复制产品</button><button v-if="!old" class="warn" @click="saveDirect(selected,true)">删除产品</button></template></div>
</template>
<template v-else-if="drawer==='客户详情'">
<h3>{{selected.name}} · {{selected.code}}</h3><p>{{selected.shop}}　{{selected.city}}　{{selected.occupation}}</p>
<p>出生日期 {{selected.birth||'未登记'}}　从业日期 {{selected.employed||'未登记'}}</p>
<div class="guide">信用等级 {{selected.level||'待核查'}} · 均值 {{mean(selected)}}<p>信用评分 {{selected.scores?.join(' / ')||'未提供'}}</p>
<strong v-if="selected.frozen" class="warn">额度冻结</strong>　{{selected.watch?'重点观察':''}}</div>
<div class="flex wrap"><button @click="go(1,'all',selected.id)">申请历史 ›</button><button v-if="riskOfficer" class="primary" @click="riskForm(selected)">风控操作</button><small v-else>{{server?'风控专员':'复核主管和贷后专员'}}可办理风控操作</small></div>
<h3>风控记录</h3><p v-for="r in selected.records">{{stamp(r.at)}} · {{r.actor}} · {{r.action}}<br>{{r.note}}</p><p v-if="!selected.records?.length">{{selected.riskAction||'暂无记录'}}</p>
<p v-for="h in selected.history">{{h.date||h.time}} · {{h.product}} · {{h.status}}</p>
</template>
<form v-else @submit.prevent="submit">
<template v-if="drawer==='系统设置'">
<div class="guide">当前数据源　{{remote?'后端':'本地'}}　<button type="button" @click="openNetwork=true">接口与数据源</button></div>
<div class="grid">
<label class="wide row"><input type="checkbox" v-model="form.approvalEnabled" :disabled="!settingsEditor">启用审批流程</label>
<label>信用预警阈值<input required type="number" v-model.number="form.riskWarningThreshold" min="0" max="1" step="0.01" :disabled="!settingsEditor"></label>
<label>每页条数<select v-model.number="form.defaultPageSize" :disabled="!settingsEditor"><option v-for="n in [5,10,20,50]" :value="n">{{n}}</option></select></label>
<small class="wide">三项信用均值低于阈值或被冻结时标记为 C。未达到预警线的观察客户和均值低于 0.60 的客户标为 B。</small>
<label class="wide">系统公告{{old?'（本浏览器）':''}}<textarea maxlength="500" v-model="form.announcement" :disabled="!settingsEditor"></textarea></label>
</div><small v-if="!settingsEditor">{{server?'系统管理员':'产品经理'}}可修改设置。</small><div v-else class="flex"><button type="button" @click="form={...(lab.defaults?.settings||cfg.settings),announcement:''}">恢复默认</button><button type="button" @click="refresh().then(settings)">重新读取</button></div>
<button type="button" class="link" @click="go(8);q='设置';search()">查看设置变更 ›</button>
</template>
<div v-if="drawer==='新增客户'" class="grid">
<label v-for="(label,k) in {name:'客户姓名',shop:'商户或工作单位',city:'城市',occupation:'职业'}">{{label}}<input required v-model.trim="form[k]"></label>
<label>出生日期<input type="date" required v-model="form.birth"></label><label>从业日期<input type="date" required v-model="form.employed"></label>
<label v-for="i in 3">信用评分 {{i}}<input required type="number" min="0" max="1" step="0.001" v-model.number="form.scores[i-1]"></label></div>
<div v-if="drawer==='风控操作'" class="grid"><p class="wide">{{selected.name}} · {{selected.code}}</p>
<label class="wide">处理动作<select required v-model="form.action"><option value="">请选择</option><template v-if="server"><option :value="selected.frozen?'UNFREEZE':'FREEZE'">{{selected.frozen?'解除冻结':'冻结额度'}}</option><option :value="selected.watch?'UNWATCH':'WATCH'">{{selected.watch?'解除观察':'重点观察'}}</option><option value="REVIEW">复核预警</option><option value="WARNING_REQUEST">登记违规警告</option><option value="PASSWORD_RESET_REQUEST">登记支付密码重置请求</option></template><template v-else><option v-for="a in cfg.actions">{{a}}</option><option v-if="selected.watch">解除观察</option><option v-if="selected.frozen">解除冻结</option></template></select></label><label v-if="server&&form.action==='REVIEW'">核查记录编号<input type="number" required min="1" v-model.number="form.evaluationId"></label>
<label class="wide">处理原因<textarea maxlength="300" required v-model.trim="form.note"></textarea></label>
<p class="wide">{{old?'执行结果由后端决定。':'冻结将阻止新申请、提交复核、复核通过和模拟放款。警告及重置密码仅登记请求，不会发送外部通知。'}}</p></div>
<div v-if="drawer==='新增申请'" class="grid">
<label>{{server?'客户':'演示客户'}}<select v-model="form.customer"><option v-for="u in lab.customers" :value="u.id">{{u.name}} · {{u.shop}}</option></select></label>
<label>产品<select @change="form.method=undefined" v-model="form.product"><option v-for="v in lab.products.filter((v:D)=>v.on)" :value="v.id">{{v.name}}</option></select></label>
<label v-if="server">还款方式<select v-model="form.method"><option :value="undefined">产品默认</option><option v-for="m in lab.products.find((v:D)=>v.id===form.product)?.methods">{{m}}</option></select></label>
<label v-for="(name,key) in {amount:'金额（元）',term:'期限（月）',income:'月净收入',debt:'其他月偿债额',months:'经营月数'}">{{name}}<input required type="number" min="0" v-model.number="form[key]"/></label><label>用途<input required v-model="form.purpose"/></label>
<div class="wide">缺失材料（勾选缺失项）<div class="flex wrap"><label v-for="d in docs" class="row"><input type="checkbox" :value="d" v-model="form.missing"/>{{d}}</label></div></div><label class="row wide"><input type="checkbox" :required="!form.draft" v-model="form.consent"/>{{server?'已核对客户资料授权':'模拟确认资料授权，全部为虚构信息'}}</label><label v-if="server" class="row"><input type="checkbox" v-model="form.draft">保存为草稿</label></div>
<ProductFields v-if="drawer==='产品配置'" :form="form" :original="original"/>
<div v-if="drawer==='发布规则'" class="guide">{{server?'确认发布当前候选策略？':'确认发布为 v'+(lab.rule.v+1)+'？'}}历史申请沿用原规则。</div>
<template v-if="drawer==='申请详情'&&c">
<div class="bar detail"><div><h2>{{c.person.name}} · {{c.person.shop}}</h2><p>{{c.id}}　{{c.state}}　{{c.owner}}</p></div><button v-if="!old&&(!server||[0,1,2,4,5,8].includes(role))" type="button" class="assist" @click="agent?.open(c.id)"><Sparkles/>助手核查</button></div>
<button type="button" class="link" @click="customer(c.person)">客户信用档案 ›</button>
<p v-if="c.person.frozen" class="warn">客户额度已冻结</p>
<p v-if="c.requestedAmount">原申请 ¥{{money(c.requestedAmount)}} / {{c.requestedTerm}} 期 · 下方为核准值</p>
<div v-if="old" class="guide">{{c.product.name}} · ¥{{money(c.amount)}}<p>当前后端提供单次审批。提交前请核对处理结果。</p></div>
<template v-else>
<div class="guide">{{c.product.name}} v{{c.product.v}}　¥{{money(c.amount)}} / {{c.term}} 期　{{c.purpose}}<p>偿付比 {{c.burden.toFixed(1)}}%　经营 {{c.months}} 个月　规则 v{{c.rule.v}}</p><b>{{c.flags.join('、')||'未命中提示'}}</b></div>
<p>缺失材料　{{c.missing.join('、')||'无'}}</p><p v-if="c.note">处理意见　{{c.note}}</p><p v-if="c.evidence">流水摘要　{{c.evidence}}</p>
<p v-if="c.s===4">剩余本金 ¥{{money(c.balance)}}　{{c.product.method==='到期一次性还本付息'?'到期日 '+c.due:'已还 '+c.paid+' 期'}}　逾期 {{c.late}} 天　{{c.follow}}</p>
<details :open="op==='模拟签约放款'||op==='整期还款'"><summary>费用与还款明细</summary><p>{{c.product.method}}，年利率 {{c.product.rate}}%，贷款利息合计 ¥{{c.quote.interest}}。示例担保机构首日收取 ¥{{c.quote.fee}} 增信费，估算年化综合成本 {{c.quote.apr}}%。无额外息费，模拟罚息为零。</p>
<div class="scroll plan"><table><thead><tr><th>期次</th><th>本金</th><th>利息</th><th>合计</th><th>状态</th></tr></thead><tbody><tr v-for="r in c.quote.plan"><td>{{c.start?r.due:r.period}}</td><td>{{r.principal}}</td><td>{{r.interest}}</td><td>{{r.total}}</td><td>{{r.total===0?'无应还款':r.period<=c.paid?'已还':c.start?'待还':'试算'}}</td></tr></tbody></table></div></details>
</template><details v-if="server&&c.finance.ledger.length"><summary>模拟流水 · 剩余应还 ¥{{money(c.finance.outstanding)}}</summary><p v-for="r in c.finance.ledger">#{{r.id}} · {{r.kind}} ¥{{money(r.amount)}} · {{r.reference_no}}</p><p v-for="r in c.history">{{r.created_at}} · {{r.note}}</p></details>
<details><summary>最近办理记录</summary><p v-for="r in c.logs">{{stamp(r[0])}}　{{r.slice(2).join(' · ')}}</p></details>
<div class="flex wrap"><button v-for="a in actions" :class="{active:a===op}" @click="choose(a)" type="button">{{a}}</button></div>
<p v-if="!actions.length&&!old">请在对应岗位办理，或查看已完成记录。</p>
<div v-if="op"><h3>{{op}}</h3>
<div v-if="['复核通过','提交放款决定'].includes(op)" class="grid">
<label>核准金额（元）<input type="number" min="1000" :max="c.amount" required v-model.number="terms.approvedAmount"></label>
<label>核准期限（月）<input type="number" min="1" :max="old?360:60" required v-model.number="terms.loanTerm"></label></div>
<label v-if="op==='驳回'">驳回原因<select required v-model="terms.rejectReason"><option value="">请选择原因</option><option v-for="reason in cfg.reasons">{{reason}}</option></select></label>
<label v-if="['补件','要求补件'].includes(op)">补件要求<input placeholder="补充材料名称或说明" :required="old||server" v-model.trim="terms.supplementText" maxlength="300"></label>
<label v-if="op==='流水核验'">导入受理前 3 个月模拟流水 CSV<input type="file" accept=".csv" @change="parseCSV"/></label>
<template v-if="server">
<label v-if="op==='补齐'">补充材料<input type="file" accept=".png,.jpg,.jpeg,.pdf" @change="(e:any)=>terms.extra.file=e.target.files[0]">已上传本次补件的可直接确认</label>
<label v-if="['分派','分派跟进'].includes(op)">接收员工内部编号<input type="number" min="1" required v-model.number="terms.extra.assignee"></label>
<template v-if="['登记跟进','分派跟进'].includes(op)"><label>下次跟进<input required type="date" v-model="terms.extra.nextContact"></label><label>承诺还款日期<input type="date" v-model="terms.extra.promisedOn"></label></template>
<label v-if="op==='部分还款'||terms.extra.amount!=null">模拟交易金额（元）<input type="number" min="0.01" step="0.01" required :readonly="op!=='部分还款'" v-model.number="terms.extra.amount"></label>
<p v-if="op==='冲正'">确认冲正最近回款流水 #{{c.reverseId}}</p>
<textarea v-if="['流水核验','补件','提交复核','分派','退回','驳回','复核通过','申请放款','分派跟进','登记跟进'].includes(op)" v-model.trim="note" placeholder="请填写处理意见" required maxlength="500"></textarea>
</template>
<select v-else-if="op==='分派'" required v-model="note"><option v-for="owner in lab.defaults?.owners">{{owner}}</option></select>
<textarea v-else-if="!['补齐','模拟签约放款','整期还款'].includes(op)" v-model="note" placeholder="请填写处理意见" required maxlength="500"></textarea>
<label class="row"><input type="checkbox" v-model="confirm" required/>已人工核对，确认{{remote?'提交至后端':'模拟操作'}}</label></div>
</template>
<button type="submit" class="primary block" v-if="(drawer!=='申请详情'||op)&&(drawer!=='系统设置'||settingsEditor)"  :disabled="pending||(drawer==='申请详情'&&seconds>0)">{{pending?'保存中':drawer==='申请详情'&&seconds?'阅读 '+seconds+' 秒':'确认'+(drawer==='申请详情'?op:'保存')}}</button>
</form></section></div>
<Agent v-if="!old" :role="role" :remote="remote" ref="agent" :actor="(current?.userName||session.actor)+'@'+role" :can-stats="!server||[0,1,2,4,5,6,8,9].includes(role)" :monitor="server?[2,8].includes(role):role===2" :engines="session.engines" :prompts="lab.defaults?.prompts||[]" @detail="detail" @changed="drawer='';refresh().catch(report)"/>
</div>
<div v-else class="panel">正在连接工作台… <button @click="openNetwork=true">选择数据源</button></div>
<button class="toast" v-if="notice&&!error" @click="error='';notice=''">{{error||notice}}　×</button>
</template>
