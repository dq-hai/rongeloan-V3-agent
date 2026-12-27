<script setup lang="ts">
import {ref,computed,defineAsyncComponent} from "vue"
import {key,call,run,tell,loading,data,config,current,logout,record,strong,refresh} from './store'
const Staff=defineAsyncComponent(()=>import('./Staff.vue'))
import {server,remote,source,mode,openNetwork} from '../network'

const pwd=ref(''),old=ref(''),again=ref(''),show=ref(false)
const loginLog=computed(()=>data.logs.filter(a=>a.kind==='登录'||a.kind==='login'))
function change(){run(async()=>{
 if(pwd.value!==again.value||(server.value?pwd.value.length<12||new TextEncoder().encode(pwd.value).length>72:strong(pwd.value)!==4||pwd.value.length<8||pwd.value.length>16)||old.value===pwd.value)throw Error('请检查密码，新密码需与旧密码不同')
 await call('/auth/change-password','POST',{username:current.value!.userName,oldPassword:old.value,newPassword:pwd.value})
 logout();tell('密码修改成功，请重新登录')
})}
function clear(){
 if(!confirm('清除当前数据源的账号记忆、公告、阅读记录和浏览器历史？'))return
 for(const storage of [localStorage,sessionStorage])for(const k of Object.keys(storage))if(k.startsWith(key('')))storage.removeItem(k)
 logout();location.reload()
}
</script>
<template>
<div v-if="current">
<section class="panel"><h2>{{current.name}} · {{current.role}}</h2>
<div class="fact"><small>登录账号</small>{{current.userName}}</div><div v-if="server" class="fact">员工编号 #{{current.id}}</div><div v-else class="fact"><small>身份证号</small>{{current.idCard?.replace(/^(.{3}).+(.{4})$/,'$1***********$2')||'未提供'}}</div>
<div class="fact"><small>账号状态</small>{{current.status||'已登录'}}</div><div class="fact"><small>注册时间</small>{{current.createdAt||'未提供'}}</div><div class="fact"><small>本次登录</small>{{current.login}}</div>
<div v-if="!server" class="fact"><small>身份信息</small>{{current.verified?'已认证':current.idCard?'已登记，未核验真伪':'未提供'}}</div>
<h3>近期登录记录</h3><p v-for="l in loginLog.slice(0,10)">{{l.time}}　{{l.detail}} · {{l.result||'成功'}}</p><p v-if="remote&&!server">仅显示当前浏览器会话记录。</p>
<div class="flex wrap tools"><button @click="logout">退出登录</button><button @click="clear">清除本地缓存</button></div></section>
<Staff v-if="server&&current.roles?.includes('ADMIN')"/>
<form class="panel" @submit.prevent="change"><h2>修改密码</h2><div class="grid"><label class="wide">当前密码<input required v-model="old" :type="show?'text':'password'"></label>
<label class="wide">新密码<input v-model="pwd" required :type="show?'text':'password'"></label><small class="wide" v-if="server">至少 12 个字符，最多 72 字节</small><small class="wide" v-else>强度 {{strong(pwd)}} / 4 · 8–16 位，包含大小写字母、数字及特殊字符</small>
<label class="wide">确认密码<input required v-model="again" :type="show?'text':'password'"></label><label class="row wide"><input type="checkbox" v-model="show">显示密码</label></div>
<button class="primary" :disabled="loading">保存修改</button></form></div>

</template>
