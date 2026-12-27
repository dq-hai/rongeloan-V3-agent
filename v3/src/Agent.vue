<script setup lang="ts">
import {ref,nextTick,computed,watch} from 'vue'
import {Sparkles,ArrowUp,X,BookOpen,ChevronRight,RotateCcw,LoaderCircle} from 'lucide-vue-next'
import {taskIndex,preset} from './agentHistory'
import {emptyContext,nextContext,memory} from './agentContext'
import {scope} from './network'
import ActionCard from './ActionCard.vue'
import PlanResult from './PlanResult.vue'
import Investigation from './Investigation.vue'
import AgentData from './AgentData.vue'
import AgentTrend from './AgentTrend.vue'
import {useWarnings} from './useWarnings'
import {api,type RecordData} from './api'
const props=defineProps<{engines:RecordData,remote:boolean,role:number,prompts:string[],actor:string,monitor:boolean,canStats:boolean}>()
const emit=defineEmits<{detail:[id:string],close:[],changed:[]}>()
const {alerts,issue,checking,refresh}=useWarnings(()=>props.monitor?props.actor:'')
const mode=ref((props.engines.local||props.engines.requestModel)?'local':'rules')
const context=ref(emptyContext())
const caseId=computed(()=>context.value.ref)
const text=ref(''),turns=ref<RecordData[]>([]),busy=ref(false),show=ref(false)
const box=ref<HTMLElement>()
const index=computed(()=>taskIndex(sessionStorage,scope(),props.actor))
const store=computed(()=>memory(sessionStorage,scope(),props.actor))
const canResume=ref(!!store.value.load())
const recent=ref(index.value.list())
const historyBox=ref<HTMLDetailsElement>()
watch(index,()=>{
 turns.value=[];text.value='';context.value=emptyContext()
 recent.value=index.value.list();canResume.value=!!store.value.load()
},{flush:'sync'})
function forget(){
 store.value.clear();canResume.value=false;context.value=emptyContext()
}
function resume(){
 const last=store.value.load()
 canResume.value=false
 if(!last)return
 context.value=last
 void send(last.topic==='policy'&&last.guide?'查看原文':last.ref?(last.topic==='profile'?'查看客户档案':'这笔申请详情'):'第一笔详情')
}
function rerun(task:string,id:string){
 if(historyBox.value)historyBox.value.open=false
 reset()
 void send((id+' '+task).trim())
}
const menu=ref<HTMLDetailsElement>(),input=ref<HTMLInputElement>()
const examples=computed(()=>{
 const local=!props.engines.requestModel
 const role=props.role
 return [
  ...(role===3?['下架产品 1','把年利率超过 5% 的贷款产品全部下架']:[]),
  ...(role===(local?0:4)?[caseId.value||context.value.customer?'把这个客户的城市改为苏州':local?'把客户 KH00001 的城市改为苏州':'把客户 客户编号 的城市改为苏州']:[]),
  ...(role===2?['登记跟进 '+(caseId.value||'申请编号')+'：已联系客户，下次联系明天']:[]),
  ...(role===(local?3:7)?['将工作台公告改为周五下午系统维护']:[])
 ]
})
function actionChanged(){
 emit('changed')
 if(props.monitor)void refresh()
}
const groups=computed(()=>{
 const local=!props.engines.requestModel
 return [
  ['客户与申请','搜索客户 …','客户清单','工作台清单','历史贷款','档案变更历史','审批记录','资产和负债总额','联系方式'],
  ['产品与财务','产品列表','产品详情 …','还款计划','交易明细','核准金额'],
  ...(local||props.role===5?[['风险','当前风控策略','策略列表','策略回放 …','风险评估记录','风险预警清单','客户风险处理记录']]:[]),
  ...(props.monitor?[['贷后','贷后提醒列表','跟进记录']]:[]),
  ['系统','系统设置','当前员工','我的日志','操作日志','操作日志 #…','查询回执 …',
    ...(!local&&props.role===9?['审计日志']:[]),...(!local&&props.role===7?['员工列表','部门列表','角色权限']:[])]
 ]
})
function choose(q:string){
 if(menu.value)menu.value.open=false
 if(q.endsWith('…')){text.value=q.slice(0,-1);input.value?.focus()}
 else void send(q)
}
const names:RecordData={planner:'自主规划',data:'数据查询',reset:'对话上下文',profile:'客户档案',lookup:'申请查询',recent:'最近申请',clarify:'需要补充信息',investigation:'综合调查',materials:'材料核查',review:'信贷调查',late:'贷后管理',risk:'风险分析',stats:'经营分析',policy:'制度检索'}
function reset(){turns.value=[];forget()}
function close(){show.value=false;emit('close')}
async function send(q:string,page=1,original?:RecordData){
 if(busy.value||!q.trim())return
 text.value='';busy.value=true
 const {customerName,...links}=context.value
 const request=original||{text:q,...links,mode:mode.value}
 turns.value.push({q,request,key:crypto.randomUUID()});if(turns.value.length>12)turns.value.shift()
 const last=turns.value.at(-1)!
 await nextTick();if(box.value)box.value.scrollTop=box.value.scrollHeight
 try{
   const r=await api('ask',{...request,page})
   if(!turns.value.includes(last))return
   last.a=r
   const label=preset(r.tool,q,r.ref||'')
   if(label&&r.source!=='guard'&&!r.warnings?.length&&(r.report?.length||Object.keys(r.facts||{}).length))
     recent.value=index.value.add(label,r.ref||'')
   context.value=nextContext(context.value,r,q)
   store.value.save(context.value);canResume.value=false
 }catch(e){last.problem=String(e)}
 finally{busy.value=false;await nextTick();box.value?.lastElementChild?.scrollIntoView({block:'start'})}
}
function open(id=''){
 show.value=true
 if(id&&!busy.value){reset();send('请生成 '+id+' 的综合调查报告')}
}
defineExpose({open,reset,show,alerts})
</script>
<template>
<div class="shade top" v-show="show" @click.self="close">
<section class="assistant">
<div class="bar"><h2><Sparkles/> 信贷助手</h2><div class="flex"><button title="清空对话" :disabled="busy" @click="reset"><RotateCcw/></button><button title="关闭助手" @click="close"><X/></button></div></div>
<select aria-label="推理模式" v-model="mode" @change="reset" :disabled="busy">
<option v-if="engines.local||engines.requestModel" value="local">{{engines.requestModel?'尝试后端模型 · 失败时回到规则':remote?'后端推理':'本机推理 · Qwen3 0.6B'}}</option><option v-if="engines.local||engines.requestModel" value="planner">自主规划 · Qwen3 多步查询</option><option value="rules">规则查数 · 无大模型</option><option v-if="engines.cloud" value="cloud">云端推理 · 传输模拟数据</option></select>
<div ref="box" class="thread">
<details v-if="examples.length" class="operations">
<summary>业务操作 · 确认后执行</summary>
<section><small>选择示例后，请替换编号和内容。发送只会生成预览。</small>
<div class="flex wrap"><button v-for="example in examples" :disabled="busy" @click="choose(example+'…')">{{example}}</button></div>
</section></details>
<details class="queries" ref="menu"><summary>业务数据查询</summary>
<section v-for="group in groups">
<small>{{group[0]}}</small><div class="flex wrap"><button v-for="label of group.slice(1)" :disabled="busy" @click="choose(label)">{{label}}</button></div>
</section></details>
<div v-if="canResume&&!turns.length" class="context"><small>可恢复本标签页 30 分钟内的查询关联，重新读取当前数据。</small>
<div class="flex"><button @click="resume">恢复上次关联</button><button @click="forget">忽略并清除</button></div></div>
<details v-if="recent.length" class="recent" ref="historyBox">
<summary>最近任务 · {{recent.length}}</summary>
<p>本标签页保留 24 小时。选择任务将按当前权限重新查询。</p>
<button v-for="row in recent" class="hint" :disabled="busy" @click="rerun(row.task,row.ref)">{{row.task}} {{row.ref}}<small>{{new Date(row.at).toLocaleTimeString('zh-CN')}}</small></button>
<button class="link" @click="recent=index.clear();forget()">清除历史</button>
</details>
<details v-if="monitor" class="monitor">
<summary>贷后提醒 · {{issue||alerts.length+' 笔'}} <small>{{remote?'授权范围前 50 笔':'本地模拟库'}}</small></summary>
<button :disabled="checking" @click="refresh">{{checking?'正在检查…':'刷新提醒'}}</button>
<details v-for="row in alerts" :key="row.id"><summary>{{row.id}} · {{row.reason}}</summary>
<p>通知草稿（未发送）</p><p>{{row.draft}}</p><button class="link" @click="close();emit('detail',row.id)">查看申请</button></details>
</details>
<section v-if="!turns.length"><div class="aid"><Sparkles/><h2>从哪项工作开始？</h2><p>{{remote?'按当前账号权限核查申请、还款和制度。权限与推理能力由服务端决定。':'读取当前模拟库，核对材料和还款记录，检索内部演示手册。'}}业务变更需核对后确认。</p></div>
<div v-if="canStats" class="flex wrap periods"><button @click="send('累计放款金额')">累计放款</button><button @click="send('贷款总笔数')">贷款笔数</button><button @click="send('客户总数')">客户数</button></div>
<div v-if="canStats" class="flex wrap periods"><button v-for="name of ['日报','周报','月报','近七天趋势']" @click="send('经营'+name)">{{name}}</button></div>
<div v-if="canStats" class="flex wrap periods"><button @click="send('最新一笔贷款申请是什么')">最新申请</button><button @click="send('最近五笔申请')">最近五笔</button></div>
<button v-if="mode==='local'||mode==='planner'" class="hint" @click="send('查询最新一笔申请的客户档案、审批记录和还款计划')">多步查询 · 最新申请的客户、审批和还款计划<ChevronRight/></button>
<button v-for="q in prompts" @click="send(q)" class="hint">{{q}}<ChevronRight/></button></section>
<article v-for="t in turns" :key="t.key"><div class="question">{{t.q}}</div>
<div v-if="t.problem" class="warn">{{t.problem}}</div>
<div v-else-if="!t.a" class="flex"><LoaderCircle class="spin"/> 正在核对数据…</div>
<div v-else class="reply"><div class="flex"><b>{{t.a.title||names[t.a.tool]||'权限检查'}}</b><small>{{t.a.model|| (t.a.source==='guard'?'已拦截':t.a.source==='rules'?(t.a.action?'规则预览':'规则查询'):'未生成')}} {{t.a.ms}} ms</small></div>
<div v-if="t.a.plan?.length>1" class="steps"><span v-for="item in t.a.plan">{{names[item]}}</span></div>
<p class="answer">{{t.a.answer}}</p>
<ActionCard v-if="t.a.action" :action="t.a.action" :busy="busy" :remote="remote" @changed="actionChanged"/>
<PlanResult v-if="t.a.orchestration" :answer="t.a" :busy="busy" @query="q=>send(q)"/>
<small v-else-if="t.a.blocked" class="warn">模型草稿已拦截 · 以核查数据为准</small>
<small v-else-if="t.a.usage">模型输出 {{t.a.usage.completion_tokens}} tokens · 请复核生成内容</small>
<p v-for="item in t.a.orchestration?[]:t.a.warnings" class="warn">{{item}}</p>
<Investigation v-if="t.a.report?.length" :result="t.a" :remote="remote" :busy="busy" @retry="open"/>
<template v-else><div class="fact" v-for="(v,k) in t.a.facts"><span>{{k}}</span><b>{{Array.isArray(v)?v.join('、')||'无':v}}</b></div>
</template>
<details v-for="row in t.a.alerts" :key="row.id"><summary>{{row.id}} · {{row.reason}}</summary><p>通知草稿（未发送）</p><p>{{row.draft}}</p></details>
<AgentData v-if="t.a.tool==='data'" :answer="t.a" :busy="busy" @query="q=>send(q)" @page="p=>send(t.q,p,t.request)"/>
<AgentTrend v-if="t.a.trend?.length" :rows="t.a.trend"/>
<div v-if="t.a.columns?.[0]!=='申请编号'" class="flex wrap"><button v-for="id in t.a.ids" @click="close();emit('detail',id)" class="link">{{id}} ›</button></div>
<details v-if="!t.a.orchestration"><summary>查看工具调用和依据</summary><p v-if="t.a.selected">模型选择 {{names[t.a.selected]}} · 实际执行 {{names[t.a.tool]}}</p><p>{{t.a.steps.join(' → ')}}</p>
<div v-for="doc in t.a.docs" class="guide"><b><BookOpen/> {{doc.id}} {{doc.title}} <small v-if="doc.source">{{doc.source}} · v{{doc.version}} · 第 {{doc.page}} 处</small></b><p>{{doc.text}}</p></div></details>
</div></article></div>
<div class="context" v-if="caseId||context.prior.length||context.guide||context.customer">
<div class="bar"><small>{{caseId?'关联申请 '+caseId:context.prior.length?'当前清单 '+context.prior.length+' 笔':''}} {{context.guide}} {{context.customerName||''}}<template v-if="caseId&&context.prior.length>1"> · {{context.prior.indexOf(caseId)+1}}/{{context.prior.length}}</template></small>
<button class="link" :disabled="busy" @click="forget">清除关联</button></div>
<div class="flex wrap" v-if="!busy">
<template v-if="context.customer&&!caseId"><button @click="send('查看客户档案')">客户档案</button><button @click="send('历史贷款')">历史贷款</button></template>
<template v-if="caseId"><button @click="send('查看客户档案')">客户档案</button><button @click="send('还缺什么材料')">缺哪些材料</button><button @click="send('风险如何')">看风险</button></template>
<button v-if="context.prior.length>1" @click="send(caseId?'下一笔详情':'第一笔详情')" :disabled="!!caseId&&caseId===context.prior.at(-1)">{{caseId?'下一笔':'第一笔'}}</button>
<button v-if="context.guide" @click="send('查看原文')">查看原文</button>
</div></div>
<form class="ask" @submit.prevent="send(text)"><input ref="input" aria-label="输入问题" placeholder="输入问题或业务操作指令" maxlength="350" v-model="text"/><button class="primary" :disabled="busy||!text.trim()"><ArrowUp/></button></form><small>{{engines.requestModel?'按岗位权限查询与执行':'仅处理演示数据'}} · 变更需确认，审批和放款由人工办理</small>
</section></div>
</template>
<style scoped>
.operations,.queries{margin:0 0 8px;padding:8px 12px;border:1px solid var(--line);border-radius:8px;font-size:13px;color:#145f56}
.operations section,.queries section{margin:10px 0}.operations .flex,.queries .flex{gap:6px;margin-top:4px}
.operations button,.queries button{font-size:12px;padding:6px 9px}
.context{background:#f1f8f7;border-radius:8px;padding:6px 10px}
.context small{overflow-wrap:anywhere;min-width:0}
.context button{font-size:12px;padding:5px 8px}
.context .flex{gap:6px;margin-top:4px}
.steps{display:flex;gap:5px;flex-wrap:wrap;margin:12px 0}
.steps span{color:#136358;border:1px solid #bcd9d4;border-radius:6px;padding:4px 6px;font-size:12px}
.thread{min-width:0;overflow-wrap:anywhere}
.recent{margin:0;font-size:13px;padding:10px 2px}.recent summary{cursor:pointer}.recent .hint{margin:5px 0;padding:9px}
.periods{margin-top:12px}.periods button{padding:8px 10px;font-size:13px}
.monitor{background:#f1f8f7;border-radius:10px;padding:12px;margin-bottom:12px;color:#175e59}
.monitor details{padding:10px 0;border-bottom:1px solid #dceae7}
.monitor summary{cursor:pointer;font-size:13px}
.monitor button{margin-top:8px}
</style>
