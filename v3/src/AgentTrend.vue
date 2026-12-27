<script setup lang="ts">
import {computed,ref} from 'vue'
import {exportCSV} from './api'
type Day={day:string,amount:string,quantity:number}
const props=defineProps<{rows:Day[]}>()
const metric=ref<'amount'|'quantity'>('amount')
const peak=computed(()=>Math.max(1,...props.rows.map(d=>Number(d[metric.value]))))
const selected=ref<Day>()
const pick=computed(()=>selected.value||props.rows.at(-1)!)
function save(){
 exportCSV('申请统计_'+props.rows[0].day+'_'+props.rows.at(-1)!.day,
  [['日期','申请笔数','申请金额（元）'],...props.rows.map(d=>[d.day,d.quantity,d.amount])])
}
</script>
<template>
<section class="report-chart">
<div class="flex wrap"><select aria-label="趋势指标" v-model="metric"><option value="amount">申请金额（元）</option><option value="quantity">申请笔数</option></select>
<button class="link" @click="save">导出经营报表</button></div>
<p aria-live="polite">{{pick.day}}　{{pick.quantity}} 笔 · {{pick.amount}} 元</p>
<div class="bars">
<button v-for="d of rows" :key="d.day" :class="{selected:pick.day===d.day}"
 :aria-label="d.day+'，'+d.quantity+' 笔，'+d.amount+' 元'" @focus="selected=d" @mouseenter="selected=d" @click="selected=d">
 <i :style="{height:(Number(d[metric])/peak*100)+'%'}"></i></button>
</div>
<div class="bar"><small>{{rows[0].day}}</small><small v-if="rows.length>1">{{rows.at(-1)?.day}}</small></div>
</section>
</template>
<style scoped>
.report-chart{background:white;padding:12px;border:1px solid var(--line);border-radius:10px;margin:12px 0}
.report-chart p{font-variant-numeric:tabular-nums;color:#195a57;font-size:13px}
.bars{display:flex;height:99px;gap:2px;justify-content:center;border-bottom:1px solid var(--line);margin-bottom:6px;background:repeating-linear-gradient(#ecf1f5 0 1px,transparent 1px 33px)}
.bars button{display:flex;align-items:end;flex:1;min-width:0;max-width:35px;border:0;background:none;padding:0;height:100%}
.bars button:hover,.bars .selected{background:#ebf7f3}
.bars i{width:100%;background:#8ecbc1;border-radius:3px 3px 0 0}
.bars .selected i{background:var(--teal)}
</style>
