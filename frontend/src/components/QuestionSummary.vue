<script setup lang="ts">
import { computed } from 'vue'
import { questions } from '../design/examples.json'
import { selected } from '../state'
import { go } from '../routes'
import Icon from './Icon.vue'
defineProps<{ compact: boolean }>()
const question = computed(() => questions[selected.question])
const answer = computed(() => {
  const { key, opts } = question.value
  return typeof key === 'string' ? key : key.map((i) => opts[i]).join(', ')
})
function decimal(n: number | null) {
  return n?.toFixed(2).replace('.', ',').replace('-', '−') ?? '—'
}
</script>
<template>
  <section>
    <header>
      <b>{{ question.id }}</b
      ><span>Редакция {{ question.vid }}</span
      >Версия {{ question.ver }}
    </header>
    <h2>{{ question.text }}</h2>
    <div class="meta">
      <span>{{ question.topic }}</span
      >{{ question.kind }}
    </div>
    <div class="options">
      <b>{{ question.opts.length ? 'Варианты ответа' : 'Открытый ответ' }}</b>
      <div>
        <span
          v-for="(option, i) in question.opts"
          :key="i"
          :class="{
            correct: Array.isArray(question.key) && question.key.includes(i),
          }"
        >
          <Icon
            v-if="Array.isArray(question.key) && question.key.includes(i)"
            name="Check"
          /><i v-else />{{ option }}</span
        >
      </div>
    </div>
    <div class="key"><small>Ключ ответа</small>{{ answer }}</div>
    <div class="criteria">
      <small>Критерии оценивания</small>{{ question.criteria }}
    </div>
    <div class="stats">
      <span><small>Различение a</small>{{ decimal(question.a) }}</span
      ><span><small>Трудность b</small>{{ decimal(question.b) }}</span
      ><span><small>Калибровка</small>{{ question.scale || '—' }}</span>
    </div>
    <footer v-if="!compact">
      <button class="btn" @click="go('27')">Открыть вопрос</button
      ><button class="btn" aria-label="Действия" @click="go('questionMenu')">
        •••
      </button>
    </footer>
  </section>
</template>
<style scoped>
section {
  padding: 20px 22px;
  font-size: 14px;
}
header,
.meta,
.stats,
footer {
  display: flex;
}
header {
  height: 39px;
  color: var(--muted);
  align-items: baseline;
  border-bottom: 1px solid var(--line);
  padding-right: 20px;
}
header b {
  width: 96px;
  color: #191a1b;
  font-size: 16px;
  font-weight: 600;
}
header span {
  flex: 1;
}
h2 {
  font-size: 17px;
  font-weight: 600;
  height: 64px;
  margin-top: 17px;
}
.meta {
  height: 40px;
  color: var(--muted);
  font-weight: 500;
}
.meta span {
  width: 53%;
}
.options {
  height: 142px;
}
.options b,
.key {
  font-weight: 500;
}
.options div {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 18px 6px;
  margin-top: 18px;
}
.options span {
  display: flex;
  gap: 4px;
  align-items: center;
  color: #323336;
}
.options .correct {
  color: #206246;
  font-weight: 500;
}
i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #92969a;
  margin: 0 6px;
}
small {
  display: block;
  color: var(--muted);
  font-size: 13px;
  font-weight: 400;
  margin-bottom: 5px;
}
.key {
  height: 76px;
}
.criteria {
  height: 78px;
}
.stats {
  border-top: 1px solid var(--line);
  height: 90px;
  padding-top: 13px;
  font-size: 15px;
  font-weight: 500;
}
.stats span {
  width: 33.33%;
}
footer {
  gap: 10px;
}
.btn {
  height: 40px;
  width: 48px;
}
.btn:first-child {
  flex: 1;
}
</style>
