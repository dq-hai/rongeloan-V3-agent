<script setup lang="ts">
import {ref} from 'vue'
import {api,exportCSV,type RecordData as D} from './api'
const props=defineProps<{result:D,remote:boolean,busy:boolean}>()
const emit=defineEmits<{retry:[id:string]}>()
const saving=ref(false),problem=ref('')
function render(value:unknown){
 if(Array.isArray(value))return value.join('、')||'无'
 if(typeof value==='boolean')return value?'是':'否'
 return value??'待核实'
}
function save(){
 const a=props.result
 exportCSV('调查报告_'+a.ref,[
  ['数据源',props.remote?'后端':'本地演示'],['报告编号',a.reportId],['复核状态',a.checked||'待复核'],
  ['章节','项目','核查记录'],
  ...a.report.flatMap((group:D)=>Object.entries(group.items).map(([key,value])=>[group.title,key,render(value)])),
  ...a.docs.map((d:D)=>['条款原文',d.id,d.text]),['执行记录','步骤',a.steps.join(' → ')]
 ])
}
async function check(decision:string){
 if(saving.value||props.result.checked)return
 const a=props.result
 saving.value=true;problem.value=''
 try{
  const r=await api('agent/check',{id:a.reportId,decision})
  a.checked=r.decision==='CHECKED'?'已核对':'已退回'
 }catch(e){problem.value=String(e)}
 finally{saving.value=false}
}
</script>
<template>
<section class="investigation">
<div class="bar"><h3>信贷调查报告</h3><button class="link" @click="save">导出调查报告</button></div>
<small>{{remote?'按当前员工权限查询':'模拟库 · 未接入正式附件和银行对账'}}</small>
<section v-for="(part,i) in result.report" :key="part.title">
<h4>{{Number(i)+1}}　{{part.title}}</h4>
<div class="fact" v-for="(value,key) in part.items"><span>{{key}}</span><b>{{render(value)}}</b></div>
</section>
<p>复核仅记录对本次报告的处理结果，申请状态保持不变。</p>
<div class="flex wrap" v-if="result.reportId">
<template v-if="!result.checked">
<button class="primary" :disabled="saving||busy" @click="check('CHECKED')">确认已核对</button>
<button :disabled="saving||busy" @click="check('RETURNED')">退回重查</button>
</template>
<strong v-else>{{result.checked}}</strong>
<button v-if="result.checked==='已退回'||problem" :disabled="busy||saving" @click="emit('retry',result.ref)">重新调查</button>
</div>
<p v-if="problem" class="warn">{{problem}}</p>
</section>
</template>
<style scoped>
.investigation{font-size:13px;overflow-wrap:anywhere}
h3{font-size:16px;margin:0}
h4{padding:9px 12px;background:#e7f3f1;color:#16645b;margin:16px 0 0;border-radius:6px}
.fact{display:grid;grid-template-columns:31% 1fr;gap:8px;align-items:start;line-height:1.65}
.fact b{text-align:right}
p{margin:12px 0}
strong{color:var(--teal)}
</style>
