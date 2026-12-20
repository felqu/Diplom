<script setup lang="ts">
import { computed, reactive, ref, onUnmounted } from 'vue'
import { questions } from '../design/examples.json'
import Brand from '../components/Brand.vue'
import Icon from '../components/Icon.vue'
import { page, go } from '../routes'
import { previewFrom, values, chosen } from '../state'

const quiz = [
  {
    text: 'Сколько дней даёт магазин на возврат товара?',
    opts: questions[0].opts,
    kind: questions[0].kind,
  },
  {
    text: 'Какие данные нужно уточнить при оформлении возврата?',
    opts: [
      'Номер заказа',
      'Причину возврата',
      'Домашний телефон коллеги',
      'Состояние товара',
    ],
    kind: questions[1].kind,
  },
  {
    text: 'Как вы объясните клиенту порядок возврата товара?',
    opts: [],
    kind: questions[2].kind,
  },
]
const preview = page.value === '35'
const series =
  preview && chosen.value.length ? chosen.value.map((i) => questions[i]) : quiz
const previewIndex = ref(0)
const index = computed(() =>
  preview
    ? previewIndex.value
    : Math.max(0, ['49', 'multi', 'free'].indexOf(page.value)),
)
const number = computed(() => index.value + (preview ? 1 : 7))
const item = computed(() => series[index.value])
const multiple = computed(() => item.value.kind === 'Несколько вариантов')
const answers = reactive<Record<number, string | number[]>>(
  Object.fromEntries(
    series.map((q, i) => [
      i,
      q.opts.length && q.kind === 'Несколько вариантов' ? [] : '',
    ]),
  ),
)
if (!preview) {
  answers[0] = quiz[0].opts[1]
  answers[1] = [0, 1]
}
const written = reactive<Record<number, string>>({})
const seconds = ref(1458)
const timer = preview
  ? undefined
  : setInterval(() => {
      if (--seconds.value === 0) {
        clearInterval(timer)
        go('timeout')
      }
    }, 1000)
onUnmounted(() => clearInterval(timer))
const time = computed(() =>
  [Math.floor(seconds.value / 60), seconds.value % 60]
    .map((n) => String(n).padStart(2, '0'))
    .join(':'),
)
function next() {
  if (!preview) go(['multi', 'free', '50'][index.value])
  else if (index.value === series.length - 1) go(previewFrom.value)
  else previewIndex.value++
}
</script>
<template>
  <main class="quiz" :class="{ preview }">
    <header>
      <Brand /><span>{{
        (preview && values.testName) || 'Стандарты сервиса'
      }}</span>
      <small v-if="preview"
        >Предпросмотр　 ·　
        {{ previewFrom === '34' ? 'Адаптивный' : 'Обычный' }} тест</small
      >
      <button v-else class="clock" @click="go('time')">
        <Icon name="Clock" />{{ time }}
      </button>
      <button v-if="preview" class="btn" @click="go(previewFrom)">
        <Icon name="ArrowLeft" />В конструктор
      </button>
      <button v-else class="btn" @click="go('leave')">Выйти</button>
    </header>
    <article>
      <div class="number">
        Вопрос {{ number }}<span v-if="preview"> из {{ series.length }}</span>
        <button v-if="!preview && number !== 7" @click="go('why')">
          Не более 30 вопросов
        </button>
      </div>
      <div class="progress">
        <i
          v-for="n in preview ? series.length : 30"
          :key="n"
          :class="{ done: n <= number, now: n === number }"
        />
      </div>
      <section :key="index">
        <h1>{{ item.text }}</h1>
        <p>
          {{
            multiple
              ? 'Выберите все подходящие ответы'
              : item.opts.length
                ? 'Выберите один ответ'
                : 'Напишите ответ своими словами'
          }}
        </p>
        <label v-for="(option, i) in item.opts" :key="i">
          <input
            v-if="multiple"
            type="checkbox"
            v-model="answers[index]"
            :value="i"
          />
          <input
            v-else
            type="radio"
            v-model="answers[index]"
            :value="option"
            name="answer"
          />
          {{ option }}
        </label>
        <template v-if="!item.opts.length">
          <textarea
            v-model="written[index]"
            maxlength="1000"
            placeholder="Опишите последовательность действий…"
            aria-label="Ваш ответ"
          />
          <small>{{ written[index]?.length || 0 }} из 1 000</small>
        </template>
      </section>
      <footer>
        <button
          v-if="preview"
          class="btn"
          :disabled="!index"
          @click="previewIndex--"
        >
          <Icon name="ChevronLeft" />Назад
        </button>
        <button v-else class="btn" @click="go('skip')">Пропустить</button>
        <button class="btn primary" @click="next">
          {{
            preview
              ? index === series.length - 1
                ? 'В конструктор'
                : 'Далее'
              : 'Ответить'
          }}
        </button>
      </footer>
    </article>
  </main>
</template>
<style scoped>
.quiz {
  background: white;
  min-height: 100vh;
  padding-bottom: 40px;
}
header,
.clock,
footer,
label,
.progress {
  display: flex;
  align-items: center;
}
header {
  padding: 0 40px;
  border-bottom: 1px solid var(--line);
  height: 81px;
  gap: 28px;
  font-size: 17px;
  font-weight: 500;
}
header .brand {
  width: 148px;
}
header .btn {
  width: 144px;
  height: 40px;
}
header small,
.clock {
  margin-left: auto;
}
.clock {
  gap: 10px;
  font-size: 20px;
}
article {
  max-width: 840px;
  margin: 67px auto 0;
  width: calc(100% - 40px);
  font-size: 16px;
}
.number {
  font-weight: 500;
}
.number button,
small,
p {
  font-weight: 400;
  color: var(--muted);
}
.number button {
  float: right;
  font-size: 15px;
}
.progress {
  gap: 4px;
  height: 12px;
  margin: 23px 0 44px;
}
i {
  flex: 1;
  background: #ebecee;
  border-radius: 1px;
  height: 4px;
}
.done {
  background: #191a1b;
}
.now {
  height: 12px;
}
section {
  min-height: 504px;
}
h1 {
  font-size: 30px;
  min-height: 100px;
}
p {
  margin-bottom: 35px;
}
label,
textarea {
  border: 1px solid var(--edge);
  border-radius: 8px;
  cursor: pointer;
  min-height: 68px;
  gap: 12px;
  padding: 12px 23px;
  margin-bottom: 12px;
}
label:has(:checked) {
  border-color: #191a1b;
  background: #ebebed;
}
textarea {
  cursor: text;
  width: 100%;
  height: 256px;
  padding: 20px;
  resize: vertical;
}
section small {
  display: block;
  text-align: right;
}
footer {
  border-top: 1px solid var(--line);
  padding-top: 31px;
  justify-content: flex-end;
  gap: 16px;
}
footer .btn {
  height: 48px;
  width: 164px;
}
footer .primary {
  width: 208px;
}
.preview header .btn {
  width: 212px;
  height: 44px;
}
.preview article {
  margin-top: 55px;
}
.preview .progress {
  gap: 0;
  margin: 23px 0 40px;
}
.preview i {
  height: 4px;
}
.preview h1 {
  font-size: 28px;
  font-weight: 600;
  min-height: 106px;
}
.preview label {
  min-height: 52px;
  margin-bottom: 9px;
  padding-left: 18px;
  gap: 18px;
}
.preview section {
  min-height: 552px;
}
.preview footer {
  justify-content: space-between;
}
button:disabled {
  background: #ebecee;
  color: var(--muted);
}
@media (max-width: 760px) {
  header {
    height: auto;
    gap: 16px;
    padding: 16px;
    flex-wrap: wrap;
  }
  header .brand {
    width: auto;
  }
  header > span:nth-child(2),
  header small {
    display: none;
  }
  header .btn {
    width: auto;
    padding: 0 16px;
  }
  article {
    margin-top: 32px;
  }
  h1 {
    font-size: 24px;
  }
  section {
    min-height: 0;
    padding-bottom: 24px;
  }
}
</style>
