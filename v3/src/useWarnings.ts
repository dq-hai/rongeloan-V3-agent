import {ref,watch,onUnmounted} from 'vue'
import {api,type RecordData} from './api'

// Keep a single current snapshot. Never carry alerts between sessions.
export function useWarnings(identity:()=>string) {
 const alerts=ref<RecordData[]>([]),issue=ref(''),checking=ref(false)
 let generation=0
 async function refresh(){
   if(!identity()||checking.value||document.hidden)return
   const id=generation
   checking.value=true
   try{
     const data=await api('ask',{text:'逾期清单',ref:'',prior:[],mode:'rules'})
     if(id!==generation)return
     if(!Array.isArray(data.alerts)||data.warnings?.length)throw Error()
     alerts.value=data.alerts
     issue.value=''
   }catch{
     if(id===generation){alerts.value=[];issue.value='暂时无法读取贷后提醒'}
   }finally{if(id===generation)checking.value=false}
 }
 watch(identity,()=>{
   generation++;alerts.value=[];issue.value='';checking.value=false
   void refresh()
 },{immediate:true})
 const timer=window.setInterval(refresh,60000)
 document.addEventListener('visibilitychange',refresh)
 onUnmounted(()=>{generation++;clearInterval(timer);document.removeEventListener('visibilitychange',refresh)})
 return {alerts,issue,checking,refresh}
}
