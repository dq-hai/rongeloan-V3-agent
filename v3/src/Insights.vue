<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {api,money,type RecordData as D} from './api'
import Bars from './admin/Bars.vue'
import {legacy} from './network'
const props=defineProps<{lab:D,product?:D}>()
const rows=ref<D[]>(),logs=ref<any[][]>([])
onMounted(async()=>{
 const part=props.product?'?product='+encodeURIComponent(props.product.id):''
 rows.value=(await api('analysis'+part)).rows
 if(props.product)logs.value=(await api('logs?page=1&q='+encodeURIComponent(props.product.name))).rows
})
const dated=(r:D)=>new Date(r.created).toLocaleDateString('sv-SE')
const metrics=computed(()=>{
 const list=rows.value||[]
 const end=Math.max(0,...list.map(a=>a.created||0))||Date.now()
 const window=Array.from({length:6},(_,i)=>{
 const d=new Date(end);d.setDate(1);d.setMonth(d.getMonth()+i-5)
 const label=d.toLocaleDateString('sv-SE').slice(0,7)
 return {label,value:list.filter(a=>dated(a).startsWith(label)).length}
 })
 const funded=list.filter(a=>a.s===4||a.s===5)
 const days=Array.from({length:7},(_,i)=>{
 const label=new Date(end-i*86400000).toLocaleDateString('sv-SE')
 return {label,value:funded.filter(a=>new Date(a.start||a.created).toLocaleDateString('sv-SE')===label).reduce((s,r)=>s+r.amount,0)}
 }).reverse()
 const passed=list.filter(a=>[3,4,5].includes(a.s)).length
 const decided=passed+list.filter(a=>a.s===6).length
 const total=list.reduce((n,a)=>n+a.requested,0)
 return {days,window,count:list.length,total,mean:list.length?money(total/list.length):'—',pass:decided?Math.round(passed/decided*1000)/10+'%':'—',
 balance:list.reduce((n,a)=>n+a.balance,0),late:list.filter(a=>a.late>0).length,funded:funded.reduce((s,r)=>s+r.amount,0)}
})
function group(items:D[],label:(v:D)=>string){
 const counts=new Map<string,number>()
 for(const item of items){const k=label(item)||'未填写';counts.set(k,(counts.get(k)||0)+1)}
 return Array.from(counts,([label,value])=>({label,value}))
}
</script>
<template>
<div v-if="rows" class="insights">
<div class="guide flex wrap"><span>受理 {{metrics.count}} 笔</span><span>累计申请 ¥{{money(metrics.total)}}</span><span>审批通过率 {{metrics.pass}}</span><span>平均申请 ¥{{metrics.mean}}</span><span>已放款 ¥{{money(metrics.funded)}}</span>
<template v-if="!legacy()"><span>在贷本金 ¥{{money(metrics.balance)}}</span><span>逾期 {{metrics.late}} 笔</span></template></div>
<small>审批通过率按有最终审批结果的申请计算。趋势截至最近申请日。{{legacy()?'缺少放款日期时按受理日归组。':''}}</small>
<div :class="product?'':'grid'">
<Bars title="近六个月申请量" :items="metrics.window"/>
<template v-if="!product">
<Bars title="近七日放款金额（元）" :items="metrics.days"/>
<Bars title="客户职业分布" :items="group(lab.customers,u=>u.occupation)"/>
<Bars title="客户申请金额（元）" :items="lab.customers.map((u:D)=>({label:u.name,value:u.total}))"/>
<Bars title="客户信用均值" :items="lab.customers.filter((u:D)=>u.scores?.length).map((u:D)=>({label:u.name,value:+(u.scores.reduce((a:number,b:number)=>a+b,0)/3).toFixed(3)}))"/>
<Bars title="产品状态分布" :items="group(lab.products,v=>v.on?'在售':v.upcoming?'即将上线':'已停售')"/>
<Bars title="申请状态分布" :items="lab.states.map((label:string,i:number)=>({label,value:lab.stats.stages[i]}))"/>
</template></div>
<template v-if="product"><h3>产品变更记录</h3><p v-for="r in logs">{{new Date(r[0]).toLocaleString()}} · {{r[2]}} · {{r[3]}}</p><p v-if="!logs.length">暂无记录</p></template>
</div><p v-else>正在汇总当前数据源…</p>
</template>
