<script setup lang="ts">
import {computed} from 'vue'
const props=defineProps<{title:string,items:{label:string,value:number}[]}>()
const max=computed(()=>Math.max(1,...props.items.map(x=>x.value)))
</script>
<template>
<section class="panel"><h2>{{title}}</h2><div class="barplot">
<div v-for="x in items"><small>{{x.label}}</small><span><b :style="{width:(x.value/max*100)+'%'}"></b></span><strong>{{x.value.toLocaleString('zh-CN')}}</strong></div>
<p v-if="!items.length">暂无记录</p></div></section>
</template>
