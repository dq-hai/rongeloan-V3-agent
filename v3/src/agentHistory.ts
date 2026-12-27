// Store only reproducible presets. Neither free text nor responses belong in browser storage.
const single=['客户档案','申请详情','调查报告','材料核查','风险核查','核查申请','贷后对账']
const aggregate=['日报','周报','月报','近七天趋势','逾期清单','工作摘要']
type Entry={task:string,ref:string,at:number}
export function taskIndex(storage:Storage,source:string,actor:string){
 const key='rong.agent.'+JSON.stringify([source,actor])
 const valid=(v:Entry)=>v&&Number.isFinite(v.at)&&v.at<=Date.now()&&v.at>Date.now()-86400000&&
  ((single.includes(v.task)&&typeof v.ref==='string'&&/^RE[a-fA-F0-9]{5,40}$/.test(v.ref))||
   (aggregate.includes(v.task)&&v.ref===''))
 function list():Entry[]{
  try{
   return JSON.parse(storage.getItem(key)||'[]').filter(valid).slice(0,10)
    .map(({task,ref,at}:Entry)=>({task,ref,at}))
  }catch{return []}
 }
 function add(task:string,ref=''){
  const item={task,ref,at:Date.now()}
  if(!valid(item))return list()
  const items=[item,...list().filter(i=>i.ref!==ref||i.task!==task)].slice(0,10)
  try{storage.setItem(key,JSON.stringify(items))}catch{return []}
  return items
 }
 function clear(){storage.removeItem(key);return []}
 return {add,list,clear}
}
export function preset(tool:string,query:string,ref:string){
 if(tool==='stats')return aggregate.find(label=>query.includes(label))||(/趋势|经营分析/.test(query)?'近七天趋势':'')
 if(tool==='late'&&!ref)return '逾期清单'
 return ({profile:'客户档案',lookup:'申请详情',investigation:'调查报告',materials:'材料核查',risk:'风险核查',review:'核查申请',late:'贷后对账'} as Record<string,string>)[tool]||''
}
