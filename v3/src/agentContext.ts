// Store only references in the current tab. Every turn reloads authorized facts.
export type Context={ref:string, prior:string[], topic:string, guide:string,customer?:number,customerName?:string}
export const emptyContext=():Context=>({ref:'',prior:[],topic:'',guide:''})
export function nextContext(previous:Context,reply:Record<string,any>,question:string):Context{
 const tool=reply.tool
 if(tool==='action')return previous
 if(tool==='reset')return emptyContext()
 if(reply.topic==='portfolio')return {...emptyContext(),topic:'portfolio'}
 if(tool==='planner'&&!reply.ref&&!reply.ids?.length&&!reply.customer)return previous
 if(!tool||tool==='clarify'||reply.source==='guard'||tool!=='planner'&&reply.warnings?.length&&!reply.ref)return previous
 if(tool==='policy'){
   return {...previous,topic:'policy',guide:reply.docs?.[0]?.id||''}
 }
 const id=reply.ref||''
 const items=(reply.ids||[]).slice(0,5)
 const prior=reply.window?.slice(0,5) || (id&&previous.prior.includes(id)?previous.prior:items)
 let topic=tool
 if(tool==='lookup'){
   if(reply.facts?.申请人)topic='customer'
   else if(/金额|多少钱|额度/.test(question))topic='amount'
   else if(/期限|多久|几期|几个月/.test(question))topic='term'
   else if(/状态|进度/.test(question))topic='status'
 }else if(tool==='review'&&/材料|缺什么|缺哪些|还缺|补什么|补哪些/.test(question))topic='materials'
 return {ref:id,prior,topic,guide:'',...(reply.customer?{customer:reply.customer,customerName:reply.customerName||reply.facts?.申请人}: {})}
}

export function memory(storage:Storage,source:string,actor:string){
 const key='rong.context.'+JSON.stringify([source,actor])
 const validId=(v:unknown)=>typeof v==='string'&&/^RE[a-fA-F0-9]{5,40}$/.test(v)
 function clear(){try{storage.removeItem(key)}catch{}}
 function save({ref,prior,topic,guide}:Context){
   if(!ref&&!prior.length&&!guide)return clear()
   try{storage.setItem(key,JSON.stringify({ref,prior,topic,guide,at:Date.now()}))}catch{}
 }
 function load():Context|undefined{
   try{
    const {ref,prior,topic,guide,at}=JSON.parse(storage.getItem(key)||'{}')
    if(Number.isFinite(at)&&at<=Date.now()&&Date.now()-at<1800000&&
       (ref===''||validId(ref))&&Array.isArray(prior)&&prior.length<=5&&prior.every(validId)&&
       typeof topic==='string'&&/^[a-z]{0,24}$/.test(topic)&&typeof guide==='string'&&guide.length<=32){
       return {ref,prior,topic,guide}
    }
   }catch{}
   clear()
 }
 return {save,load,clear}
}
