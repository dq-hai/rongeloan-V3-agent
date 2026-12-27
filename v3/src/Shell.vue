<script setup lang="ts">
import {ref,onMounted,defineAsyncComponent} from 'vue'
import {pendingReceipt as receipt,server,legacy,mode,base,remote,reason,broken,uncertain,openNetwork,insecure,saveRoute,probe,boot} from './network'
import App from './App.vue'
import {error} from './api'
import {current,signedOut,init,notice} from './admin/store'
import Login from './admin/Login.vue'
const Console=defineAsyncComponent(()=>import('./admin/Console.vue'))
const receiptKey='rong.route.v3.receipt.'+base
const receiptInfo=ref('')
async function lookup(){
 const {send}=await import('./online')
 try{
 const r=await send('receipts/'+encodeURIComponent(receipt.value))
 receiptInfo.value='已确认 · '+JSON.stringify(r)
 }catch(e:any){receiptInfo.value=e.status===404?'当前账号尚未查到回执。请核对账号和服务端日志，避免重复提交。':e.message}
}
function dismiss(){sessionStorage.removeItem(receiptKey);receipt.value=receiptInfo.value=uncertain.value=''}
const consoleOpen=ref(false)
const ready=ref(false),selection=ref(mode),address=ref(base),info=ref(''),busy=ref(false)
const modes=[['local','仅本地','读取本机文件与数据库，不连接业务后端'],['auto','自动切换','优先后端，离线时整页切回本地'],['remote','仅后端','连接失败时停止读取，避免混用数据']]
async function test(){
 info.value='正在测试…';busy.value=true
 try{info.value=await probe(address.value)}catch(e:any){info.value=e.message}finally{busy.value=false}
}
function save(){try{saveRoute(selection.value,selection.value==='local'?base:address.value)}catch(e:any){info.value=e.message}}
function retry(){location.reload()}
onMounted(async()=>{
 if(location.hash.startsWith('#admin'))history.replaceState(null,'',location.pathname+location.search)
 await boot()
 try{await init()}catch{broken.value='界面配置不可用，请确认本机服务已启动'}
 ready.value=true
})
</script>
<template>
<div class="netwarn" v-if="server&&current&&receipt">
待核对请求 {{receipt}} <button @click="lookup">查询回执</button>{{receiptInfo}} <button v-if="receiptInfo.startsWith('已确认')" @click="dismiss">已核对</button></div>
<div class="netwarn" v-if="reason||uncertain">
<span v-if="reason">自动托底 · {{reason}}。当前为本地独立数据，修改不会同步至后端。</span>
<span v-if="uncertain">{{uncertain}}</span>
<button v-if="uncertain" @click="saveRoute('local','')">打开本地数据</button><button @click="retry">重新连接</button><button @click="openNetwork=true">更改路径</button>
</div>
<main v-if="!ready||broken" class="connecting panel">
<h2>{{broken?'无法读取后端数据':'正在连接工作区…'}}</h2><p>{{broken}}</p>
<div class="flex wrap"><button @click="openNetwork=true">选择数据源</button><button @click="retry">重试</button>
</div></main>
<Login v-else-if="signedOut||((legacy()||server)&&!current)"/><App v-else :key="current?.userName||'demo'"/>
<div class="shade top netlayer" v-if="openNetwork&&!consoleOpen" @click.self="openNetwork=false">
<section class="drawer">
<div class="bar"><h2>选择数据源</h2><button @click="openNetwork=false">关闭</button></div>
<h3>信贷工作台</h3><p>当前使用{{remote?'后端 '+base:'本机数据'}}。所有操作共用同一条路径。保存后刷新页面。</p>
<button class="routepick" v-for="m in modes" :class="{chosen:selection===m[0]}" @click="selection=m[0]">
<strong>{{m[1]}}</strong><small>{{m[2]}}</small></button>
<label>后端 API 基础地址<input type="url" v-model="address" placeholder="https://example.com/api/v3" @input="info=''"></label>
<p>请输入可信服务的完整地址，需允许本页面跨域访问。推荐使用 HTTPS。测试不会提交账号或业务数据。</p>
<p v-if="insecure(address)" class="warn">HTTP 未加密，仅限隔离测试，禁止使用真实账号和资料。</p>
<p class="guide" v-if="info">{{info}}</p>
<div class="flex wrap"><button :disabled="busy||!address" @click="test">测试接口</button><button class="primary" @click="save" :disabled="busy">保存并切换</button></div>
<p>填写以 /v1 结尾的地址可使用旧接口。仅开放该服务实际提供的能力。</p>
<button v-if="legacy()&&current" @click="consoleOpen=true">接口测试台</button>
<a v-else-if="!remote" href="/docs" target="_blank">本地接口测试台</a>
</section></div>
<Console v-if="consoleOpen" @close="consoleOpen=false;openNetwork=false"/>
<button v-if="notice||error" class="toast" @click="error='';notice=''">{{error||notice}} ×</button>
</template>
<style>
.netlayer{z-index:25}.netlayer .drawer{width:min(480px,100%)}.netlayer label,.netlayer input{display:block;width:100%;margin-top:8px}
.netlayer .flex{margin:22px 0}.routepick{display:grid;text-align:left;justify-content:start;gap:1px;width:100%;margin:13px 0;padding:15px 18px;white-space:normal}
.routepick.chosen{background:#e6f7f4;color:#007668;border:1px solid #018b7c}
.netwarn{position:sticky;top:0;z-index:5;background:#fff1d5;color:#874907;padding:8px 14px;text-align:center}
.netwarn button{padding:3px 9px;margin-left:8px}.connecting{margin:12vh auto;max-width:520px}
.netbtn{color:var(--teal);font-size:13px}.netbtn:before{content:'';background:#139e89;width:7px;height:7px;border-radius:50%}
@media(max-width:640px){.netbtn{padding:6px;font-size:12px}.netbtn:before{display:none}header .assist{padding:6px;font-size:12px}header .assist svg{display:none}header select{max-width:90px}}

.ops .fact{min-height:42px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.ops button.fact{padding:9px 13px}.ops .fact span{max-width:70%;text-align:right}
.ops .panel,.ops .drawer{overflow-wrap:anywhere}
.barplot{max-height:440px;overflow:auto}
.loginarea{min-height:100vh;display:grid;grid-template-columns:1fr 1fr;align-items:center;background:linear-gradient(118deg,#10273c 0%,#12493f 49%,#f1f6f8 49.1%);padding:6vh 10vw;gap:8vw}
.loginintro h1{font-size:clamp(32px,4vw,66px);line-height:1.35;margin:20px 0;color:white;letter-spacing:1px}
.loginintro p,.loginintro small{color:#bfdbd8;font-size:15px}.loginintro button{border-color:#ffffff66;background:transparent;color:white;margin-top:35px}
.authform{display:grid;gap:14px;padding:clamp(18px,3vw,42px);max-width:470px;width:100%;box-shadow:0 25px 80px #0d283312;justify-self:center}
.authform>label{display:grid;gap:6px}.authform button{margin:0}
.barplot>div{display:grid;grid-template-columns:minmax(72px,1fr) 2fr auto;align-items:center;gap:10px;margin:15px 0}
.barplot span,.barplot b{display:block;height:10px;border-radius:6px;background:#f0f4f7}.barplot b{background:#1f9e91}
.barplot>div:nth-child(even) b{background:#778fd5}.barplot strong{font-size:13px;font-weight:500}
@media(max-width:800px){.loginarea{grid-template-columns:100%;padding:30px 16px;background:#112f40;gap:20px}.loginintro{margin:auto;width:min(470px,100%)}.loginintro h1,.loginintro p{display:none}.loginintro button{float:right;margin:0}.ops .grid,.ops .charts{grid-template-columns:1fr}.ops .tools input{max-width:100%}}
@media print{.ops:has(.drawer) *{visibility:hidden}.ops .drawer,.ops .drawer *{visibility:visible!important}.ops .drawer button{display:none}.ops .drawer,.ops .shade{position:absolute;inset:0;width:100%;height:auto;overflow:visible;box-shadow:none}.ops .barplot{max-height:none}body:has(.drawer){overflow:visible}}

.shade:has(pre.guide){z-index:26}.netlayer:has(+.shade){display:none}
</style>
