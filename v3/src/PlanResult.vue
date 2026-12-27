<script setup lang="ts">
import {computed} from 'vue'
import type {RecordData} from './api'
import AgentData from './AgentData.vue'
import AgentTrend from './AgentTrend.vue'
const props=defineProps<{answer:RecordData,busy:boolean}>()
defineEmits<{query:[q:string]}>()
const flow=computed(()=>props.answer.orchestration)
</script>
<template>
<section class="planner">
<div class="flow">
<strong>{{flow.fallback?'已切换到规则':'执行计划'}}</strong>
<small>{{flow.decisions.length}} 轮模型决策 · {{flow.calls.length}} 次接口调用</small>
<ol>
<li v-for="item in flow.plan" :key="item.name">
<span>{{item.name}}</span>
<small>{{item.requires.length?'依赖 '+item.requires.join('、'):'可直接查询'}}</small>
<b v-if="flow.completed.includes(item.name)">完成</b>
<b v-else class="skip">{{flow.skipped.includes(item.name)?'未完成':'未执行'}}</b>
</li>
</ol>
<details>
<summary>查看模型选择和实际调用</summary>
<p v-for="(round,i) in flow.decisions" :key="i">
<small v-if="round.observation">{{round.observation}}</small>
第 {{Number(i)+1}} 轮{{round.phase}} · {{round.tools.join(' → ')}}
</p>
<p v-if="!flow.decisions.length">没有可用的模型计划。</p>
<div class="call" v-for="(call,i) in flow.calls" :key="i">
<span>{{Number(i)+1}}. {{call.name}}<code>GET /{{call.path}}</code></span>
<small>{{call.status}} · {{call.ms}} ms</small>
</div>
</details>
</div>
<p class="note" v-for="item in answer.warnings">{{item}}</p>
<section class="part" v-for="(part,i) in answer.sections" :key="i">
<strong>{{part.title}}</strong> <small>{{part.ref}}</small>
<div v-for="(value,key) in part.facts" class="fact">
<span>{{key}}</span><b>{{Array.isArray(value)?value.join('、')||'无':value}}</b>
</div>
<AgentData v-if="part.columns" :answer="{...part,more:false,page:1}" :busy="busy" @query="q=>$emit('query',q)"/>
<small v-if="part.columns&&!part.rows.length">本页没有匹配记录</small>
<AgentTrend v-if="part.trend?.length" :rows="part.trend"/>
</section>
</section>
</template>
<style scoped>
.flow{background:#edf6f4;border:1px solid #cee4df;padding:12px;border-radius:10px;color:#164d49;font-size:13px}
.flow>small,.flow p small,code{display:block;margin-top:4px}
.flow ol{padding-left:0;margin:12px 0;list-style:none}
.flow li{display:grid;grid-template-columns:minmax(65px,1fr) 1.7fr auto;gap:8px;align-items:center;padding:6px 0}
.flow b{font-size:12px;color:#007968}.flow .skip{color:#98521e}
.flow details{border-top:1px solid #cee4df;padding-top:10px}
.flow summary{cursor:pointer;font-weight:600}
.call{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 0}
.call small{flex-shrink:0}code{font-size:11px;overflow-wrap:anywhere}
.planner .note{font-size:13px;line-height:1.55;color:#795022;margin:8px 0}
.part{border-top:1px solid var(--line);margin-top:14px;padding-top:14px}
.part strong{font-size:15px;margin-right:6px}
</style>
