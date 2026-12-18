<script setup lang="ts">
import { questions } from '../design/examples.json'
import { chosen, selected, mandatory } from '../state'
import { page, go } from '../routes'
import Icon from './Icon.vue'
function open(n: number) {
  selected.question = n
  go('27')
}
function remove(n: number) {
  selected.remove = n
  go('removeItem')
}
</script>
<template>
  <section>
    <header>
      <h2>Вопросы теста</h2>
      <button class="btn" @click="go('30')">Калибровка</button
      ><button class="btn primary" @click="go('pickQuestions')">
        <Icon name="Plus" />Выбрать вопросы
      </button>
    </header>
    <div class="row titles">
      <span>№</span><span>Формулировка</span><span>Версия</span
      ><span>{{ page === '34' ? 'Обязательный' : 'Тип ответа' }}</span>
    </div>
    <div class="list">
      <div v-for="(n, i) in chosen" :key="n" class="row">
        <span>{{ i + 1 }}</span><button
          :title="questions[n].text"
          @click="open(n)"
        >
          {{ questions[n].text }}
        </button>
        <span>v{{ questions[n].ver }}</span>
        <input
          v-if="page === '34'"
          type="checkbox"
          v-model="mandatory"
          :value="n"
          :aria-label="'Обязательный вопрос ' + (i + 1)"
        />
        <span v-else>{{ questions[n].kind.split(' ')[0] }}</span>
        <button :aria-label="'Убрать вопрос ' + (i + 1)" @click="remove(n)">
          <Icon name="X" />
        </button>
      </div>
    </div>
    <footer>
      {{
        chosen.length
          ? '1–' + chosen.length + ' из ' + chosen.length
          : 'Нет вопросов'
      }}
      ·
      {{
        page === '34'
          ? 'Обязательные вопросы　' +
            chosen.filter((i) => mandatory.includes(i)).length
          : 'В порядке показа'
      }}
    </footer>
  </section>
</template>
<style scoped>
header {
  display: flex;
  height: 73px;
  align-items: center;
  gap: 12px;
  padding: 0 24px;
  border-bottom: 1px solid var(--line);
}
h2 {
  font-size: 18px;
  font-weight: 600;
  flex: 1;
}
.btn {
  height: 40px;
  width: 146px;
}
.primary {
  width: 216px;
}
.row {
  display: grid;
  grid-template-columns: 48px 356px 92px 120px 22px;
  padding-right: 4px;
  color: var(--muted);
  align-items: center;
  height: 48px;
  margin: 0 22px;
  border-bottom: 1px solid var(--line);
  font-size: 14px;
}
.titles {
  font-size: 13px;
  height: 46px;
}
.list {
  height: 288px;
  overflow: auto;
}
.row button:first-of-type {
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
  color: #191a1b;
  font-weight: 500;
  margin-right: 14px;
}
input {
  margin-left: 32px !important;
}
footer {
  color: var(--muted);
  font-size: 14px;
  margin: 16px 22px;
}
</style>
