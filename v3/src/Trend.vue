<script setup lang="ts">
import {computed,ref} from 'vue'
import {type RecordData} from './api'
const props=defineProps<{stats:RecordData}>()
const days=ref(14)
const series=computed(()=>Object.keys(props.stats.trend).slice(-days.value).map(k=>({key:k.slice(5).replace('-','/'),counts:props.stats.trend[k]})))
const max=computed(()=>Math.max(4,4*Math.ceil(Math.max(...series.value.map(x=>x.counts[0]))/4)))
const x=(i:number)=>28+i*560/(days.value-1)
const y=(v:number)=>165-146*v/max.value
function path(j:number){return series.value.map((s,i)=>(i?'L':'M')+x(i)+' '+y(s.counts[j])).join(' ')}
</script>
<template><div class="panel"><div class="bar"><h2>申请趋势</h2><div class="segments"><button v-for="n in [7,14]" :class="{on:n===days}" @click="days=n">{{n}} 天</button></div></div>
<div class="legend"><i/>受理申请 <i class="blue"/>其中已通过复核</div>
<svg viewBox="0 0 615 200" class="chart" role="img" aria-label="受理与已复核趋势">
<defs><linearGradient id="grad" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#09b396" stop-opacity=".22"/><stop offset="1" stop-color="#09b396" stop-opacity="0"/></linearGradient></defs>
<g v-for="i in [0,1,2,3,4]"><path :d="'M28 '+y(i*max/4)+'H588'" stroke="#dae4ec" stroke-dasharray="4 5"/><text x="1" :y="y(i*max/4)+4">{{i*max/4}}</text></g>
<path :d="path(0)+'V165H28Z'" fill="url(#grad)"/>
<g v-for="j in [0,1]" :stroke="j?'#7187df':'#0a9986'"><path :d="path(j)" fill="none" stroke-width="2.6" stroke-linejoin="round"/>
<circle v-for="(s,i) in series" :cx="x(i)" :cy="y(s.counts[j])" r="3.2" fill="white" stroke-width="1.8"><title>{{s.key}} · {{s.counts[j]}} 笔</title></circle></g>
<text v-for="(s,i) in series" v-show="days===7||i%2===1||!i" :x="x(i)" y="190" text-anchor="middle">{{s.key}}</text></svg></div></template>
