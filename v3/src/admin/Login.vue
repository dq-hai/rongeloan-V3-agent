<script setup lang="ts">
import {ref,computed,onUnmounted} from 'vue'
import {config,login,key,call,run,loading,tell,strong} from './store'
import {server,remote,openNetwork} from '../network'
const tab=ref(0),user=ref(localStorage.getItem(key('remember'))||''),pwd=ref(''),again=ref(''),show=ref(false),caps=ref(false)
const name=ref(''),card=ref(''),assigned=ref(''),remember=ref(!!user.value)
const policy=ref(''),seconds=ref(0),end=ref(false),agree=ref(false)
const seen=ref<string[]>(JSON.parse(localStorage.getItem(key('read'))||'[]'))
const cfg=computed(()=>config.value!),read=computed(()=>Object.keys(cfg.value.policies).every(k=>seen.value.includes(k)))
let timer=0
function view(k:string){
 policy.value=k;end.value=false;seconds.value=seen.value.includes(k)?0:cfg.value.policies[k].seconds
 clearInterval(timer);timer=window.setInterval(()=>{if(seconds.value&&!document.hidden)seconds.value--},1000)
}
function understood(){
 if(!seen.value.includes(policy.value))seen.value.push(policy.value)
 localStorage.setItem(key('read'),JSON.stringify(seen.value))
 policy.value='';agree.value=read.value;clearInterval(timer)
}
function check(){if(!read.value)view(Object.keys(cfg.value.policies).find(k=>!seen.value.includes(k))!);else agree.value=!agree.value}
onUnmounted(()=>clearInterval(timer))
function change(i:number){tab.value=i;pwd.value=again.value='';show.value=false;assigned.value=''}
function submit(){
 run(async()=>{
 if(!tab.value){
 if(!user.value.match(/^\d{6}$/)&&(server.value||user.value!==cfg.value.demo.username))throw Error('请输入六位数字账号')
 if(!agree.value){check();return}
 if(remember.value)localStorage.setItem(key('remember'),user.value);else localStorage.removeItem(key('remember'))
 await login(user.value,pwd.value)
 }else if(server.value){
 if(pwd.value!==again.value||pwd.value.length<12||new TextEncoder().encode(pwd.value).length>72)throw Error('请检查密码长度和两次输入')
 if(tab.value===1){
 const r=await call('/auth/register','POST',{name:name.value,password:pwd.value})
 user.value=assigned.value=r.username
 }else{
 await call('/auth/reset-password','POST',{token:card.value,newPassword:pwd.value})
 change(0);tell('密码已重置，请重新登录')
 }
 pwd.value=again.value=card.value=name.value=''
 }else{
 const id=card.value.toUpperCase()
 if(name.value.length<2||!/^\d{17}[\dX]$/.test(id)||'10X98765432'[[7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2].reduce((s,w,i)=>s+w*Number(id[i]),0)%11]!==id[17])throw Error('姓名或身份证号校验失败')
 if(pwd.value!==again.value||strong(pwd.value)!==4||pwd.value.length<8||pwd.value.length>16)throw Error('请检查密码长度、强度和两次输入')
 const data={name:name.value,idCard:id}
 if(tab.value===1){
 const r=await call('/auth/register','POST',{...data,password:pwd.value})
 assigned.value=r.username||r.userName
 if(!assigned.value)throw Error('未收到分配的账号，请联系管理员核对')
 user.value=assigned.value
 }else{await call('/auth/reset-password','POST',{...data,newPassword:pwd.value});change(0);tell('密码已重置，请重新登录')}
 pwd.value=again.value=card.value=name.value=''
 }
 })
}
function demo(){run(()=>login(cfg.value.demo.username,cfg.value.demo.password))}
async function copy(){await navigator.clipboard.writeText(assigned.value);tell('账号已复制')}
</script>
<template>
<section class="loginarea">
<div class="loginintro"><small>融e贷　/　信贷工作台</small><h1>融e贷</h1><p>申请审批　·　客户档案　·　贷后管理</p></div>
<form class="panel authform" @submit.prevent="submit">
<div class="bar"><h2>{{(server?['员工登录','申请员工账号','重置密码']:['管理员登录','注册管理员账号','找回密码'])[tab]}}</h2>
<button type="button" class="netbtn" @click="openNetwork=true">{{remote?'后端':'本地'}}数据</button></div>
<template v-if="assigned"><h3>注册成功，请保存分配的账号</h3><p v-if="server">请联系管理员分配岗位并激活。</p><h1>{{assigned}}</h1><button type="button" @click="copy">复制账号</button><button type="button" @click="change(0)">去登录</button></template>
<template v-else>
<p v-if="!remote">本地独立环境，仅填写虚构信息</p>
<label v-if="!tab">登录账号<input v-model.trim="user" required autocomplete="username" placeholder="六位数字账号"></label>
<label v-else-if="server&&tab===2">管理员发放的重置码<input required type="password" v-model.trim="card"></label><template v-else><label>姓名<input v-model.trim="name" required></label><label v-if="!server">身份证号<input required v-model.trim="card" maxlength="18"></label></template>
<label>{{tab?'新密码':'密码'}}<input :type="show?'text':'password'" required v-model="pwd" @keyup="caps=$event.getModifierState('CapsLock')" :autocomplete="tab?'new-password':'current-password'"></label>
<small v-if="caps" class="warn">已开启大写锁定</small>
<template v-if="tab"><small v-if="server">至少 12 个字符，最多 72 字节</small><small v-else>强度 {{strong(pwd)}} / 4 · 8–16 位，含大小写字母、数字和特殊符号</small>
<label>确认密码<input required v-model="again" :type="show?'text':'password'"></label></template>
<div class="flex wrap"><label><input type="checkbox" v-model="show">显示密码</label>
<label v-if="!tab"><input type="checkbox" v-model="remember">记住账号</label>
<button v-if="!tab" class="link" type="button" @click="change(2)">忘记密码</button></div>
<div v-if="!tab"><input type="checkbox" aria-label="已阅读协议" :checked="agree" @change="(e:any)=>{check();e.target.checked=agree}"> 我已阅读并同意
<button class="link" type="button" v-for="(p,k) in cfg.policies" @click="view(String(k))">{{seen.includes(String(k))?'✓ ':''}}{{p.title}}</button></div>
<button class="primary block" :disabled="loading">{{['立即登录','注册并获取账号','验证并重置密码'][tab]}}</button>
<button type="button" class="link" @click="change(tab?0:1)">{{tab?'返回登录':'注册账号'}}</button>
<button type="button" v-if="!remote&&!tab" @click="demo" :disabled="loading">进入本地演示</button>
<small v-if="!remote&&!tab">初始演示账号 {{cfg.demo.username}}　初始密码 {{cfg.demo.password}}</small>
</template></form>
<div class="shade" v-if="policy"><section class="drawer"><div class="bar"><h2>{{cfg.policies[policy].title}}</h2><button @click="policy=''">关闭</button></div>
<p style="white-space:pre-line;height:60vh;overflow:auto;line-height:2;margin:24px 0" :ref="(el:any)=>{if(el&&el.scrollHeight<=el.clientHeight)end=true}" @scroll="(e:any)=>{const t=e.target;end=t.scrollTop+t.clientHeight>=t.scrollHeight-3}">{{cfg.policies[policy].text}}</p>
<button class="primary" :disabled="!!seconds||!end" @click="understood">{{seconds?'请阅读 '+seconds+' 秒':end?'我已完整阅读':'请滑动至底部'}}</button></section></div>
</section>
</template>
