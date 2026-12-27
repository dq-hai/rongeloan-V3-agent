<script setup lang="ts">
import {ref,onUnmounted} from 'vue'
import {api,type RecordData} from './api'
const props=defineProps<{action:RecordData,remote:boolean,busy:boolean}>()
const emit=defineEmits<{changed:[]}>()
const receipt=ref<RecordData>(),waiting=ref(false),problem=ref('')
const expired=ref(Date.now()>=props.action.expiresAt)
const timer=setTimeout(()=>expired.value=true,Math.max(0,props.action.expiresAt-Date.now()))
onUnmounted(()=>clearTimeout(timer))
async function decide(decision:'CONFIRM'|'CANCEL'){
 if(props.busy||waiting.value||receipt.value||expired.value)return
 waiting.value=true;problem.value=''
 try{
  const r=await api('agent/actions',{id:props.action.id,decision})
  if(r.id!==props.action.id||!['EXECUTED','CANCELLED'].includes(r.status))throw Error('回执异常，请核对操作日志')
  receipt.value=r
  clearTimeout(timer)
  if(r.status==='EXECUTED')emit('changed')
 }catch(e){problem.value=e instanceof Error?e.message:'请求未确认，请核对操作日志'}
 finally{waiting.value=false}
}
</script>
<template>
<section class="action-card">
 <header><b>{{remote?'后端数据':'本地演示'}} · {{action.items.length}} 项</b>
 <small v-if="!receipt&&!expired">{{new Date(action.expiresAt).toLocaleTimeString('zh-CN',{hour12:false})}} 前有效</small></header>
 <section v-for="item of action.items" :key="item.target" class="change">
  <strong>{{item.label}}</strong>
  <small>编号 {{item.target}} · v{{item.version}} · {{item.field}}</small>
  <div><span>原值</span>{{item.before||'未设置'}}</div>
  <div><span>变更后</span><b>{{item.after}}</b></div>
 </section>
 <footer aria-live="polite">
  <p v-if="problem" class="warn">{{problem}}</p>
  <template v-if="receipt">
   <b>{{receipt.status==='EXECUTED'?'已执行 '+receipt.count+' 项':'已取消，未变更业务数据'}}</b>
   <small>请求编号 {{receipt.requestId}}</small>
  </template>
  <small v-else-if="expired">预览已过期，请重新发起。</small>
  <div v-else class="flex">
   <button class="primary" :disabled="busy||waiting" @click="decide('CONFIRM')">{{waiting?'正在处理…':'确认执行'}}</button>
   <button :disabled="busy||waiting" @click="decide('CANCEL')">取消操作</button>
  </div>
 </footer>
</section>
</template>
<style scoped>
.action-card{margin:12px 0;border:1px solid #b2d7cf;background:white;border-radius:10px;overflow:hidden}
header,footer,.change{padding:12px 14px}header,footer{background:#edf8f5;color:#105c50}
header{display:flex;gap:4px;justify-content:space-between;align-items:center;flex-wrap:wrap}
small{display:block;font-size:12px;overflow-wrap:anywhere}
.change{border-top:1px solid var(--line);font-size:14px;line-height:1.6}
.change div{display:grid;grid-template-columns:58px minmax(0,1fr);margin-top:5px;overflow-wrap:anywhere;white-space:pre-wrap}
.change span{color:#63758b}.change b{color:#006d60}
footer .flex{flex-wrap:wrap;gap:8px}footer small{margin-top:4px}
</style>
