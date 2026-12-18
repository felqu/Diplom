<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Field } from '../model'
import { values, setValue } from '../state'
import Icon from './Icon.vue'
const props = defineProps<{ field: Field; label?: string }>()
const value = computed({
  get: () => values[props.field.key] ?? props.field.value ?? '',
  set: (v) => setValue(props.field.key, v),
})
const title = computed(
  () => props.field.caption || props.label || props.field.placeholder,
)
const date = computed(() =>
  /^usersFilter\.(since|until)$/.test(props.field.key),
)
const secret = computed(() => /пароль|подтверждение/i.test(props.label ?? ''))
const show = ref(false)
function file(event: Event) {
  const f = (event.target as HTMLInputElement).files?.[0]
  if (f) value.value = f.name
}
</script>
<template>
  <label class="field" :class="{ empty: !value }">
    <Icon v-if="field.search" name="Search" />
    <template v-if="date"
      >{{ field.placeholder }} {{ value.split('-').reverse().join('.')
      }}<input
        class="date"
        v-model="value"
        type="date"
        :aria-label="title" /><Icon name="Calendar"
    /></template>
    <template v-else-if="field.key === 'file.Выбранный файл'"
      >{{ value }}<input type="file" :aria-label="title" @change="file"
    /></template>
    <template v-else-if="field.choices"
      ><select v-model="value" :aria-label="title">
        <option v-for="choice in field.choices" :key="choice" :value="choice">
          {{ choice || field.placeholder }}
        </option></select
      ><Icon name="ChevronDown"
    /></template>
    <textarea
      v-else-if="field.area"
      v-model="value"
      :aria-label="title"
      :placeholder="field.placeholder"
    />
    <template v-else>
      <input
        :type="secret && !show ? 'password' : 'text'"
        v-model="value"
        :aria-label="title"
        :placeholder="field.placeholder"
      />
      <button
        v-if="secret"
        type="button"
        aria-label="Показать или скрыть пароль"
        @click="show = !show"
      >
        <Icon :name="show ? 'Eye' : 'EyeOff'" />
      </button>
    </template>
  </label>
</template>
<style scoped>
.field {
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 14px;
  position: relative;
  white-space: nowrap;
}
.field:focus-within {
  outline: 2px solid #343637;
  outline-offset: 1px;
}
.empty,
svg {
  color: var(--muted);
}
input,
textarea,
select {
  flex: 1;
  width: 100%;
  min-width: 0;
  height: 100%;
  outline: none;
  appearance: none;
  text-overflow: ellipsis;
}
input,
textarea {
  color: #191a1b;
}
textarea {
  resize: none;
  padding-top: 11px;
}
select {
  padding-right: 22px;
}
select + svg,
.date + svg {
  position: absolute;
  right: 12px;
  pointer-events: none;
}
input[type='file'],
.date {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}
.date::-webkit-calendar-picker-indicator {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
}
</style>
