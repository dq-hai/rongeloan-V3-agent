<script setup lang="ts">
import type {RecordData} from './api'
defineProps<{answer:RecordData,busy:boolean}>()
defineEmits<{query:[q:string],page:[page:number]}>()
</script>
<template>
<section class="data-view" v-if="answer.columns">
<div class="grid-scroll" v-if="answer.rows.length" tabindex="0">
<table :aria-label="answer.title">
<thead><tr><th v-for="col of answer.columns">{{col}}</th></tr></thead>
<tbody><tr v-for="(row,i) in answer.rows" :key="i">
<td v-for="(v,j) in row">
<button v-if="j===0&&answer.choices?.[i]" class="link" :disabled="busy" @click="$emit('query',answer.choices[i])">{{v}} ›</button>
<button v-else-if="j===0&&answer.columns[0]==='申请编号'" class="link" :disabled="busy" @click="$emit('query',v+' 申请详情')">{{v}} ›</button>
<template v-else>{{v}}</template>
</td></tr></tbody></table>
</div>
<div class="bar tools" v-if="answer.page>1||answer.more">
<button :disabled="busy||answer.page===1" @click="$emit('page',answer.page-1)">上一页</button>
<small>第 {{answer.page}} 页</small>
<button :disabled="busy||!answer.more" @click="$emit('page',answer.page+1)">下一页</button>
</div>
</section>
</template>
<style scoped>
.data-view{margin:12px 0}
.grid-scroll{overflow:auto;max-height:315px;background:white;border-radius:8px;border:1px solid var(--line)}
.grid-scroll table{width:100%;min-width:0;font-size:12px;line-height:1.6;text-align:left;border-spacing:0}
.grid-scroll th,.grid-scroll td{padding:9px;min-width:58px;max-width:200px;word-break:break-word;white-space:normal;vertical-align:top;border-bottom:1px solid var(--line)}
.grid-scroll th{white-space:nowrap;position:sticky;top:0;background:#eaf4f3;color:#195a57}
.grid-scroll td:first-child{min-width:85px}
.grid-scroll .link{max-width:150px;white-space:normal;overflow-wrap:anywhere;text-align:left;font-size:12px}
.tools{margin-top:8px}.tools button{font-size:12px;padding:5px 10px}
</style>
