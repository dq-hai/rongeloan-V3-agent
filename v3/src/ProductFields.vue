<script setup lang="ts">
import {computed} from 'vue'
import {type RecordData as D} from './api'
import {config} from './admin/store'
import {legacy,server} from './network'
const props=defineProps<{form:D,original?:D}>()
const cfg=computed(()=>config.value!)
const fields:Record<string,string>={name:'产品名称',method:'还款方式',category:'分类',minAmount:'最低额度（元）',limit:'最高额度（万元）',minTerm:'最短期限（月）',maxTerm:'最长期限（月）',minAge:'最低年龄',maxAge:'最高年龄',fee:'增信费率 %',rate:'年利率 %',sellingPoints:'核心卖点',description:'产品说明',on:'在售',upcoming:'即将上线'}
const band=computed(()=>cfg.value.rates[props.form.category])
const changed=computed(()=>Object.keys(fields).filter(k=>props.original&&props.original[k]!==props.form[k]).map(k=>fields[k]))
</script>
<template>
<div class="grid">
<div class="wide guide"><strong>{{form.name||'产品预览'}}</strong>　{{form.method}} · 年利率 {{form.rate}}% · 最高 {{form.limit}} 万元<p>已填写 {{Object.keys(fields).filter(k=>String(form[k]??'').trim()).length}} / {{Object.keys(fields).length}}　{{original?'变更项 '+(changed.join('、')||'无'):''}}</p></div>
<label>产品名称<input required maxlength="24" v-model.trim="form.name"></label>
<label>产品分类<select required v-model="form.category"><option v-for="c in cfg.categories">{{c}}</option></select></label>
<label class="wide">还款方式<select v-model="form.method" required><option v-for="m in cfg.methods">{{m}}</option><option v-if="server">先息后本</option></select></label>
<label v-for="k in ['minAmount','limit','minTerm','maxTerm','minAge','maxAge','rate',...(legacy()?[]:['fee'])]">{{fields[k]}}<input required type="number" min="0" :step="['rate','fee'].includes(k)?0.01:k==='limit'?0.0001:1" v-model.number="form[k]"></label>
<small v-if="band" class="wide">内部利率参考 {{band.min}}% – {{band.max}}% <b class="warn" v-if="form.rate<band.absMin||form.rate>band.absMax">超出参考区间，请核查</b></small>
<label class="wide">核心卖点（每行一项）<textarea v-model="form.sellingPoints" maxlength="600"></textarea></label>
<label class="wide">产品说明<textarea v-model="form.description" maxlength="2000"></textarea></label>
<label class="wide" v-if="!legacy()||!form.id">销售状态<select :value="form.on?'on':form.upcoming?'next':'off'" @change="(e:any)=>{form.on=e.target.value==='on';form.upcoming=e.target.value==='next'}"><option value="on">在售</option><option value="next">即将上线</option><option value="off">已停售</option></select></label>
</div>
</template>
