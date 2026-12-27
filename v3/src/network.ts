import {ref} from 'vue'

const key='rong.route.v3'
export const mode=localStorage.getItem(key)||'local'
export const base=localStorage.getItem(key+'.url')||''
const local='/api/v3'
const isV1=(url:string)=>/\/v1\/?$/.test(url)
export const openNetwork=ref(false)
export const reason=ref(sessionStorage.getItem(key+'.offline')||'')
sessionStorage.removeItem(key+'.offline')
export const remote=ref(mode!=='local'&&!reason.value)
export const pendingReceipt=ref(sessionStorage.getItem(key+'.receipt.'+base)||'')
export const server=ref(false)
export const legacy=()=>remote.value&&isV1(base)
export const broken=ref('')
export const uncertain=ref('')
export const source=()=>remote.value?base:local
export const scope=()=>'v3@'+source()
export function address(raw:string){
 const url=new URL(raw.trim())
 if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.search||url.hash)throw Error('请输入完整的 HTTP(S) 接口地址，不含凭据或参数')

 const result=url.href.replace(/\/+$/,'')
 if(result===location.origin+local)throw Error('这是当前本地接口，请直接选择本地模式')
 return result
}
export function insecure(raw:string){
 try{const url=new URL(raw);return url.protocol==='http:'&&!['localhost','127.0.0.1','[::1]'].includes(url.hostname)}
 catch{return false}
}
export function saveRoute(value:string,url:string){
 const clean=value==='local'?base:url.trim()?address(url):''
 if(!clean&&value!=='local')throw Error('请先填写后端 API 地址')
 if(value!=='local'&&insecure(clean)&&!confirm('这个 HTTP 后端没有传输加密。请仅使用隔离测试环境与虚构数据。继续切换？'))return
 localStorage.setItem(key+'.url',clean)
 localStorage.setItem(key,value)
 location.reload()
}
class NetworkDown extends Error {}
export async function request(url:string,options:RequestInit={},timeout=7000){
 let r:Response
 try{
  r=await fetch(url,{...options,cache:'no-store',redirect:'error',signal:AbortSignal.timeout(timeout)})
 }catch{throw new NetworkDown('连接失败或超时，请核对地址、网络及跨域授权')}

 let obj
 try{obj=await r.json()}catch(e){
  if(r.ok&&!(e instanceof SyntaxError))throw new NetworkDown('读取响应中断')
  obj=null
 }
 if([502,503,504].includes(r.status)&&!obj?.code)throw new NetworkDown('后端暂不可用，HTTP '+r.status)
 if(!r.ok||!server.value&&obj?.code!=null&&![0,200].includes(Number(obj.code))){
  const msg=obj?.message||obj?.detail
  throw Object.assign(new Error(typeof msg==='string'?msg:'请求被拒绝，HTTP '+r.status),{status:r.status,code:obj?.code})
 }
 if(obj===null&&r.status!==204)throw Error('接口未返回 JSON，请核对 API 路径')
 return obj
}
export async function probe(url:string,activate=false){
 const classic=isV1(url)
 const path=classic?'/loan/products':'/health'
 try{
  const data=await request(address(url)+path,{},3500)
  if(classic?!Array.isArray(data?.data?.list??data?.data??data?.list):data?.status!=='ok')throw Error('响应格式与所选接口版本不符')
  if(!classic&&data?.mode==='server'&&data.requiresAuth){
   if(!data.businessReady)throw new NetworkDown('后端业务数据库尚未就绪')
   if(activate)server.value=true
   return '正式服务可用，需要员工登录'
  }
 }catch(e:any){
  if(classic&&[401,403].includes(Number(e.status)))return '后端已响应，业务数据需登录后读取'
  throw e
 }
 return '接口可用'
}
export async function boot(){
 if(!remote.value)return
 try{await probe(base,true)}
 catch(e:any){
  if(mode==='auto'&&e instanceof NetworkDown){reason.value=e.message;remote.value=false}
  else broken.value=e.message
 }
}
// Keep one source for the entire workspace. Never replay a mutation on another origin.
export function target(path:string){
 if(legacy()&&['/auth/change-password','/api/admin/change-password'].includes(path))return new URL(base).origin+path
 return source()+path
}
export async function routed(path:string,options:RequestInit,safe:boolean,timeout=7000){
 const online=remote.value
 try{return await request(target(path),options,timeout)}
 catch(e:any){
  if(online&&e instanceof NetworkDown){
   if(!safe){
    const id=new Headers(options.headers).get('X-Request-ID')
    if(server.value&&id)pendingReceipt.value=id
    if(server.value&&id)sessionStorage.setItem(key+'.receipt.'+base,id)
    uncertain.value='后端请求未得到确认。没有改写本地数据，也不会自动重发。请先在后端核对结果。'+(server.value&&id?' 请求编号 '+id:'')
    throw Error(uncertain.value)
   }
   if(mode==='auto'){
    sessionStorage.setItem(key+'.offline',e.message)

    location.reload()
   }else broken.value=e.message
  }
  throw e
 }
}
