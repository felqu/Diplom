<script setup lang="ts">
import { people } from '../design/examples.json'
import { participants } from '../state'
import { go } from '../routes'
import Icon from './Icon.vue'
</script>
<template>
  <section>
    <h2>
      Участники <span>{{ participants.length }}</span>
    </h2>
    <button class="btn" @click="go('participants')">
      <Icon name="Plus" />Выбрать участников
    </button>
    <div class="list">
      <div v-for="(n, i) in participants" :key="n" class="person">
        <span>{{
          people[n].name
            .split(' ')
            .map((x) => x[0])
            .join('')
        }}</span>
        <div>
          {{ people[n].name }}<small>{{ people[n].email }}</small>
        </div>
        <button
          :aria-label="'Исключить ' + people[n].name"
          @click="participants.splice(i, 1)"
        >
          <Icon name="X" />
        </button>
      </div>
    </div>
    <footer>
      Персональных назначений <b>{{ participants.length }}</b>
    </footer>
  </section>
</template>
<style scoped>
section {
  padding: 22px 24px;
}
h2,
footer,
.person {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
h2 {
  font-size: 18px;
  font-weight: 600;
}
h2 span,
.person button,
small {
  color: var(--muted);
  font-weight: 500;
}
.btn {
  margin: 34px 0 17px;
  width: 100%;
}
.list {
  height: 517px;
  overflow: auto;
}
.person {
  height: 74px;
  border-bottom: 1px solid var(--line);
  font-weight: 500;
  gap: 16px;
  padding-right: 6px;
}
.person span {
  display: grid;
  place-items: center;
  background: #f0f0f1;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  font-size: 13px;
}
.person button {
  margin-left: auto;
}
small {
  display: block;
  font-size: 13px;
  font-weight: 400;
  margin-top: 5px;
}
footer {
  font-size: 14px;
  border-top: 1px solid var(--line);
  padding-top: 30px;
}
b {
  font-size: 17px;
  font-weight: 600;
}
</style>
