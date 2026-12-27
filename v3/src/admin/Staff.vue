<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {current,run,tell,loading,type D} from './store'
import {send} from '../online'
const staff=ref<D[]>([]),options=ref<D>(),offset=ref(0),department=ref(''),resetCode=ref('')
async function refresh(){
 options.value=await send('staff/options')
 staff.value=await send('staff?offset='+offset.value)
}
onMounted(()=>run(refresh))
function page(n:number){offset.value+=n;run(refresh)}
function add(){run(async()=>{
 await send('staff/departments',{name:department.value})
 department.value='';await refresh()
})}
function save(row:D,action=''){
 if(!confirm('确认操作 '+row.username+'？修改岗位会撤销此员工的现有会话。'))return
 run(async()=>{
  resetCode.value=''
  const path='staff/'+row.id
  if(action){
   const result=await send(path+'/'+action,{})
   resetCode.value=result.token||''
  }else await send(path,{departmentId:row.departmentId,role:row.roleCode,status:row.status},'PUT')
  tell('操作成功');await refresh()
 })
}
</script>
<template>
<section class="panel" v-if="options">
<h2>员工与部门</h2>
<form @submit.prevent="add" class="flex wrap"><input v-model.trim="department" required maxlength="80" placeholder="新部门名称"><button :disabled="loading">新建部门</button></form>
<p v-if="resetCode" class="guide">一次性重置码有效期 15 分钟，请通过可信方式交付。<br><code style="overflow-wrap:anywhere">{{resetCode}}</code><button @click="resetCode=''">隐藏</button></p>
<details v-for="r in staff" :key="r.id">
<summary>#{{r.id}} · {{r.username}} · {{r.name}} · {{r.status}}</summary>
<fieldset :disabled="loading||r.id===current?.id" class="grid">
<label>部门<select v-model="r.departmentId"><option v-for="o in options.departments" :value="o.id">{{o.name}}</option></select></label>
<label>岗位<select v-model="r.roleCode"><option v-for="o in options.roles" :value="o.code">{{o.name}}</option></select></label>
<label>状态<select v-model="r.status"><option disabled value="PENDING">待激活</option><option value="ACTIVE">启用</option><option value="FROZEN">冻结</option></select></label>
<button :disabled="!r.roleCode||!r.departmentId||r.status==='PENDING'" @click="save(r)">保存分配</button>
<button @click="save(r,'revoke')">退出所有会话</button><button @click="save(r,'reset-token')">发放重置码</button>
</fieldset>
</details>
<button :disabled="loading||!offset" @click="page(-100)">前一页</button><button :disabled="loading||staff.length<100" @click="page(100)">后一页</button>
</section>
</template>
