<script setup lang="ts">
import { computed, ref } from 'vue'
import { routes, href } from '../routes'
import Brand from '../components/Brand.vue'
const query = ref('')
const groups = computed(() => {
  const result = new Map<string, string[]>()
  for (const [id, route] of Object.entries(routes)) {
    if (!route.title.toLowerCase().includes(query.value.trim().toLowerCase()))
      continue
    const title = route.category
    if (!result.has(title)) result.set(title, [])
    result.get(title)!.push(id)
  }
  return [...result.entries()]
})
</script>
<template>
  <main>
    <a :href="href('1')"><Brand /></a>
    <h1>Все экраны</h1>
    <input
      v-model="query"
      placeholder="Поиск по названию"
      type="search"
      aria-label="Поиск по названию"
    />
    <section v-for="[title, ids] in groups" :key="title">
      <h2>{{ title }}</h2>
      <div>
        <a v-for="id in ids" :key="id" :href="href(id)">{{
          routes[id].title.replace(/^.*? · /, (s) =>
            s.startsWith(title) ? '' : s,
          )
        }}</a>
      </div>
    </section>
    <p v-if="!groups.length">Ничего не найдено</p>
  </main>
</template>
<style scoped>
main {
  max-width: 1200px;
  margin: auto;
  padding: 32px;
}
h1,
h2 {
  margin: 36px 0 18px;
}
h2 {
  font-size: 18px;
}
input {
  width: min(100%, 440px);
  background: white;
  padding: 12px 16px;
  border: 1px solid var(--edge);
  border-radius: 8px;
}
section div {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 8px;
}
section a {
  padding: 12px;
  background: white;
  border: 1px solid var(--line);
  border-radius: 8px;
}
</style>
