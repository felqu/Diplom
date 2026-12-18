<script setup lang="ts">
import { computed } from 'vue'
import { prepare, activate } from '../state'
import type { Layout } from '../model'
import { routes } from '../routes'
import Grid from './Grid.vue'
const props = defineProps<{ id: string }>()
const designs = import.meta.glob<Layout>(
  '../design/{screens,overlays}/*.json',
  { eager: true, import: 'default' },
)
const layout = computed(() => {
  const r = routes[props.id]
  return designs[
    '../design/' + (r.parent ? 'overlays' : 'screens') + '/' + r.slug + '.json'
  ]
})
const items = computed(() => prepare(props.id, layout.value))
</script>
<template>
  <Grid
    :items="items"
    :width="layout.width"
    :style="{
      width: layout.width + 'px',
      height: layout.height + 'px',
      background: layout.color,
      borderRadius: layout.radius + 'px',
    }"
    @activate="activate($event, layout)"
  />
</template>
