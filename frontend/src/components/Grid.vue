<script setup lang="ts">
import { computed, type CSSProperties } from 'vue'
import type { Block } from '../model'
import Icon from './Icon.vue'
import Participants from './Participants.vue'
import QuestionSummary from './QuestionSummary.vue'
import TestQuestions from './TestQuestions.vue'
import Editor from './Editor.vue'
const props = defineProps<{ items: Block[]; width: number }>()
const emit = defineEmits<{ activate: [block: Block] }>()
// Adjacent elements share grid lines. Unbounded labels use their natural width.
const grid = computed(() => {
  const cuts = [
    ...new Set([
      0,
      props.width,
      ...props.items.flatMap((o) => [o.x, o.x + (o.width || 0)]),
    ]),
  ].sort((a, b) => a - b)
  const rows = [...new Set([0, ...props.items.map((o) => o.y)])].sort(
    (a, b) => a - b,
  )
  const tracks = (arr: number[], unit: string) =>
    arr
      .slice(1)
      .map((n, i) => 'minmax(0,' + (n - arr[i]) + unit + ')')
      .join(' ')
  return {
    cuts,
    rows,
    style: {
      gridTemplateColumns: tracks(cuts, 'fr'),
      gridTemplateRows: tracks(rows, 'px') + ' 0px',
    },
  }
})
function style(o: Block): CSSProperties {
  const { cuts, rows } = grid.value
  const text = o.text !== undefined && !o.button
  const line = o.dx !== undefined
  const start = cuts.indexOf(o.x) + 1
  const end = o.width ? cuts.indexOf(o.x + o.width) + 1 : cuts.length
  return {
    gridColumn: start + ' / ' + end,
    gridRow: rows.indexOf(o.y) + 1,
    justifySelf: o.width ? 'stretch' : 'start',
    height: o.height ? o.height + 'px' : undefined,
    fontSize: o.size ? o.size + 'px' : undefined,
    fontWeight: o.weight,
    textAlign: o.align,
    letterSpacing: (o.size ?? 0) > 23 ? '-.025em' : undefined,
    color: text || (o.icon && !o.button) ? o.color : o.ink,
    background:
      text || (o.icon && !o.button) ? 'transparent' : o.color || 'transparent',
    boxShadow: o.border ? 'inset 0 0 0 1px ' + o.border : 'none',
    borderRadius: (o.radius || 0) + 'px',
    ...(line
      ? {
          width: Math.hypot(o.dx!, o.dy!) + 'px',
          height: '3px',
          transformOrigin: '0 0',
          transform: 'rotate(' + Math.atan2(o.dy!, o.dx!) + 'rad)',
        }
      : {}),
  }
}
function tag(o: Block) {
  if (o.button || o.action) return 'button'
  if (o.size === 32) return 'h1'
  if (o.size === 18 && o.weight === 600) return 'h2'
  return o.text ? 'span' : 'div'
}
const labels: Record<string, string> = {
  X: 'Закрыть',
  Ellipsis: 'Действия',
  ArrowUpRight: 'Открыть',
  ChevronRight: 'Подробнее',
}
</script>
<template>
  <div class="grid" :style="grid.style">
    <template v-for="(o, i) in items" :key="o.field?.key || i">
      <Participants v-if="o.component === 'participants'" :style="style(o)" />
      <TestQuestions
        v-else-if="o.component === 'testQuestions'"
        :style="style(o)"
      />
      <QuestionSummary
        v-else-if="o.component === 'question'"
        :compact="o.width === 470"
        :style="style(o)"
      />
      <Editor
        v-else-if="o.field"
        :field="o.field"
        :label="o.label"
        :style="style(o)"
      />
      <component
        v-else
        :is="tag(o)"
        :style="style(o)"
        :disabled="o.button && !o.action ? true : undefined"
        :aria-label="
          o.action && !o.text
            ? o.label || labels[o.icon ?? ''] || o.icon
            : undefined
        "
        :class="{
          btn: o.button,
          link: o.action && !o.button,
          auto: o.text && !o.width,
          copy: o.text && !o.button,
          graphic: !o.action && !o.button && !o.text && !o.items,
        }"
        v-on="
          o.action
            ? {
                click: (e: Event) => {
                  e.stopPropagation()
                  emit('activate', o)
                },
              }
            : {}
        "
      >
        <Icon v-if="o.icon" :name="o.icon" :size="o.button ? 18 : o.width" />
        <template v-if="o.text">{{ o.text }}</template>
        <Grid
          v-if="o.items?.length"
          :width="o.width!"
          :items="o.items"
          @activate="emit('activate', $event)"
        />
      </component>
    </template>
  </div>
</template>
<style scoped>
.grid {
  display: grid;
  align-items: start;
  width: 100%;
  height: 100%;
  text-align: left;
}
.grid > * {
  min-width: 0;
}
.copy {
  white-space: pre-wrap;
  overflow-wrap: break-word;
  line-height: 1.32;
}
.auto,
.btn {
  white-space: pre;
}
.btn {
  gap: 10px;
}
.link:hover {
  outline: 2px solid #30303440;
  outline-offset: 2px;
}
.graphic {
  pointer-events: none;
}
.link > svg {
  margin: auto;
}
</style>
