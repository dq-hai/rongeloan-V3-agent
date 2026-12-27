import {ref} from 'vue'
import {access} from './admin/store'
import {legacy,routed,server} from './network'
export const error=ref('')
export const money=(v:number)=>Number(v).toLocaleString('zh-CN',{maximumFractionDigits:2})
export const stamp=(t:number)=>new Date(t).toLocaleString('zh-CN',{hour12:false})
export type RecordData=Record<string,any>
export async function api(path:string,data?:unknown):Promise<RecordData>{
 if(server.value)return (await import('./online')).onlineApi(path,data as RecordData)
 if(legacy())return (await import('./legacy')).legacyApi(path,data as RecordData)
 const isFile=data instanceof FormData
 return routed('/'+path,{method:data===undefined?'GET':'POST',credentials:'include',headers:{...(access()?{Authorization:'Bearer '+access()}:{}),'X-Lab':'1','X-Request-ID':crypto.randomUUID(),...isFile?{}:{'Content-Type':'application/json'}},body:isFile?data:JSON.stringify(data)},data===undefined||path.startsWith('session?')||['quote','replay','ocr','ask'].includes(path),['ask','ocr'].includes(path)?90000:7000)
}
export function report(e:unknown){error.value=e instanceof Error?e.message:'服务暂时不可用'}
export function exportCSV(name:string,data:unknown[][]){
 const rows=data.map(row=>row.map(v=>{
 let s=String(v??'')
 if(/^[\s]*[+=@-]/.test(s))s="'"+s
 return '"'+s.replaceAll('"','""')+'"'
 }).join(',')).join('\r\n')
 const el=document.createElement('a')
 el.href=URL.createObjectURL(new Blob(['\uFEFF'+rows],{type:'text/csv;charset=utf-8'}))
 el.download=name+'.csv';el.click();setTimeout(()=>URL.revokeObjectURL(el.href),3000)
}
