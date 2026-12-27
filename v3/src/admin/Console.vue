<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {config,call,loading,run,refresh,tell,type D} from './store'
import {remote,target} from '../network'
const emit=defineEmits<{close:[]}>()
const pick=ref(4),path=ref(''),body=ref(''),result=ref(''),elapsed=ref(''),custom=ref(''),use=ref(true)
const ep=computed(()=>config.value!.endpoints[pick.value])
function choose(p:D){
 path.value=p.path||ep.value.path
 body.value=p.body?JSON.stringify(p.body,null,2):''
 result.value=elapsed.value=''
}
watch(ep,p=>{choose(p);use.value=p.auth;custom.value=''},{immediate:true})
function send(){
 run(async()=>{
 const start=performance.now()
 result.value=''
 try{
 const expected=ep.value.path.split('?')[0].replace(/\/(?:\d+|APL-[\d]+)(?=\/|$)/g,'/[A-Za-z0-9_-]+')
 if(!new RegExp('^'+expected+'$').test(path.value.split('?')[0]))throw Error('请保留接口路径，仅修改编号或查询参数')
 const method=ep.value.method,payload=body.value?JSON.parse(body.value):undefined
 if(method!=='GET'&&!confirm('该请求会提交到 '+target(path.value)+'，确认执行？'))return
 if(remote.value&&path.value==='/loan/apply'&&!custom.value)throw Error('申请接口需要用户令牌')
 if(remote.value&&path.value==='/loan/apply')delete payload.userId
 const r=await call(path.value,method,payload,use.value?(custom.value||undefined):'',true)
 result.value=JSON.stringify(r,null,2)
 if(method!=='GET'&&ep.value.auth&&path.value!=='/auth/change-password')await refresh()
 }catch(e:any){result.value=(e.status||'')+' '+e.message}
 finally{elapsed.value=Math.round(performance.now()-start)+' ms'}
 })
}
async function copy(){await navigator.clipboard.writeText(result.value);tell('已复制响应')}
</script>
<template>
<div class="shade"><section class="drawer">
<div class="bar"><h2>接口测试台</h2><button @click="emit('close')">关闭</button></div>
<div class="grid"><label class="wide">接口<select v-model.number="pick"><option v-for="(e,i) in config?.endpoints" :value="i">{{e.method}} · {{e.name}}</option></select></label>
<label class="wide">路径与参数<input v-model="path"></label>
<div class="wide flex wrap"><button v-for="p in ep.prefills" @click="choose(p)">{{p.label}}</button></div>
<label class="wide row"><input type="checkbox" v-model="use">携带令牌</label>
<label class="wide" v-if="use">自定义令牌<input type="password" autocomplete="off" placeholder="留空使用当前会话" v-model="custom"></label>
<label class="wide" v-if="ep.method!=='GET'">JSON 请求体<textarea rows="8" v-model="body"></textarea></label>
<small class="wide">{{ep.method}} {{target(path)}}</small></div>
<div class="flex"><button class="primary" :disabled="loading" @click="send">发送</button><button :disabled="!result" @click="copy">复制响应</button><small>{{elapsed}}</small></div>
<pre class="guide" style="white-space:pre-wrap;overflow-wrap:anywhere" v-if="result">{{result}}</pre>
</section></div>
</template>
