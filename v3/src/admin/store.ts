import {reactive,ref} from 'vue'
import {server,routed,remote,scope,request,legacy} from '../network'
import {report,stamp,type RecordData as D} from '../api'
export type {D}
export const config=ref<D>()
export const data=reactive<{products:D[],loans:D[],users:D[],settings:D,logs:D[]}>({products:[],loans:[],users:[],settings:{},logs:[]})
export const current=ref<D>(),loading=ref(false),notice=ref(''),loaded=ref(false)
let token='',timer=0,renewal='',expires=0
let refreshing:Promise<void>|undefined
function credentials(result:D){
 token=result.token
 renewal=result.refreshToken
 expires=Date.now()+(result.expiresIn-90)*1000
}
export async function authorized(){
 if(!token||!current.value)throw Error('请重新登录')
 if(Date.now()>=expires){
  const before=token
  refreshing??=call('/refresh','POST',{refreshToken:renewal},'',true).then(result=>{
   if(token===before)credentials(result)
  }).catch(e=>{if(token===before)logoutExpired();throw e}).finally(()=>{refreshing=undefined})
  await refreshing
 }
 if(!token)throw Error('请重新登录')
 return token
}
export const signedOut=ref(false)
export const access=()=>token
export const key=(s:string)=>'rong.ops.'+scope()+'.'+s
export function tell(s:string){notice.value=s;clearTimeout(timer);timer=window.setTimeout(()=>notice.value='',4500)}
export function strong(s:string){return [/[a-z]/,/[A-Z]/,/\d/,/[^A-Za-z0-9\s]/].filter(x=>x.test(s)).length}
export function logout(){
 if(!legacy()&&token)void call('/logout','POST',{}).catch(()=>{})
 if(!legacy()&&!server.value)void routed('/signout',{method:'POST',credentials:'include',headers:{'X-Lab':'1'}},false).catch(()=>{})
 signedOut.value=true;current.value=undefined;renewal=token='';loaded.value=false
 Object.assign(data,{products:[],loans:[],users:[],settings:{},logs:[]})
}
export function record(kind:string,target:string,detail:unknown){
 if(!remote.value)return
 const event={kind,target,detail,time:stamp(Date.now()),user:current.value?.userName}
 data.logs=[event,...data.logs].slice(0,80)
 sessionStorage.setItem(key('logs.'+current.value?.userName),JSON.stringify(data.logs))
}
export async function call(path:string,method='GET',body?:D,override?:string,raw=false):Promise<any>{
 const headers:Record<string,string>={}
 const bearer=override??token
 if(bearer)headers.Authorization='Bearer '+bearer
 if(body)headers['Content-Type']='application/json'
 if(!legacy())headers['X-Lab']='1'
 try{
 const result=await routed(legacy()?path:'/identity'+path,{method,headers,body:body?JSON.stringify(body):undefined,credentials:'omit'},method==='GET'||path==='/admin/login'||path==='/login')
 if(result?.success===false)throw Error(result.message||'接口未确认操作')
 return raw?result:result?.data??result
 }catch(e:any){
 if(Number(e.status)===401&&current.value&&!raw)logoutExpired()
 if(legacy()&&Number(e.status)===404){
  const backup:Record<string,string>={'/admin/login':'/login','/auth/register':'/api/admin/register','/auth/reset-password':'/api/admin/reset-password','/auth/change-password':'/api/admin/change-password'}
  if(backup[path])return call(backup[path],method,body,override,raw)
 }
 throw e
 }
}
export function logoutExpired(){signedOut.value=true;renewal=token='';current.value=undefined;loaded.value=false;Object.assign(data,{users:[],loans:[],products:[],settings:{},logs:[]})}
export async function login(username:string,password:string){
 const result=await call('/admin/login','POST',{userName:username,username,password})
 if(!result?.token)throw Error('登录响应缺少令牌')
 credentials(result)
 current.value={...result.user,userName:result.user?.userName||username,login:stamp(Date.now())}
 signedOut.value=false
 if(legacy()){
 data.logs=JSON.parse(sessionStorage.getItem(key('logs.'+current.value!.userName))||'[]')
 record('登录',username,navigator.platform)
 }
 if(!legacy())data.logs=await call('/logs')
}
async function all(path:string){
 const rows:D[]=[]
 for(let page=1;page<=500;page++){
  const r=await call(path+'?page='+page+'&pageSize=100')
  const list=r?.list??r
  if(!Array.isArray(list))throw Error('列表返回格式异常 '+path)
  if(!list.length&&rows.length<r.total)throw Error('分页结果不完整，请检查接口')
  rows.push(...list)
  if(!r.total||rows.length>=Number(r.total))return rows
 }
 throw Error('分页过多，请缩小数据集')
}
export async function refresh(){
 try{
  const [users,loans,products,settings,logs]=await Promise.all([all('/user/list'),all('/loan/applications'),all('/loan/products'),call('/settings'),remote.value?data.logs:call('/logs')])
  if(!current.value)return
  if(typeof settings?.approvalEnabled!=='boolean')throw Error('设置格式不兼容')
  Object.assign(data,{users,loans,products,settings,logs})
  loaded.value=true
 }catch(e){report(e);throw e}
}
export async function run(fn:()=>Promise<unknown>){
 if(loading.value)return
 loading.value=true
 try{await fn()}catch(e){report(e)}finally{loading.value=false}
}
export async function init(){
 config.value=(await request('/api/v3/identity/catalog')).data
}
export function excel(rows:D[]){
 const cell=(x:any)=>'<Cell><Data ss:Type="String">'+String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')+'</Data></Cell>'
 const table=[['姓名','客户编号','工作类型','单位','信用均值','风险等级','贷款数'],...rows.map(u=>[u.name,u.code,u.occupation,u.shop,u.scores?.length?(u.scores.reduce((a:number,b:number)=>a+b,0)/3).toFixed(3):'—',u.level,u.count])]
 const book='<?xml version="1.0" encoding="UTF-8"?><?mso-application progid="Excel.Sheet"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet ss:Name="用户档案"><Table>'+table.map(r=>'<Row>'+r.map(cell).join('')+'</Row>').join('')+'</Table></Worksheet></Workbook>'
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([book],{type:'application/vnd.ms-excel'}))
 a.download='用户档案.xml';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
