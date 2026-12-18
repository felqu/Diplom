<script setup lang="ts">
import { computed } from 'vue'
import { current, go, href } from '../routes'
import Icon from './Icon.vue'
import Brand from './Brand.vue'
import navigation from '../design/navigation.json'
const nav = computed(() => navigation[current.value.role ?? '2'])
</script>
<template>
  <div class="portal">
    <aside>
      <a :href="href('screens')" aria-label="Мера — все экраны"><Brand /></a>
      <nav>
        <template v-for="(link, index) in nav.links" :key="index">
          <a
            v-if="link"
            :href="href(link.to)"
            :aria-current="link.to === current.active ? 'page' : undefined"
          >
            <Icon :name="link.icon" />{{ link.title }}</a
          >
          <hr v-else />
        </template>
      </nav>
      <button class="help" @click="go('help')">
        <Icon name="CircleHelp" />Помощь
      </button>
      <footer>
        <span>{{ nav.initials }}</span>
        <a :href="href('4')"
          >{{ nav.user }}<small>{{ nav.title }}</small></a
        >
        <button aria-label="Меню аккаунта" @click="go('account')">
          <Icon name="ChevronsUpDown" />
        </button>
      </footer>
    </aside>
    <main>
      <header>
        <span>{{ nav.title }}</span><Icon name="ChevronRight" /><b>{{
          current.section
        }}</b>
        <button class="search" @click="go('search')">
          <Icon name="Search" />Поиск<small>⌘ K</small>
        </button>
        <button class="bell" aria-label="Уведомления" @click="go('bell')">
          <Icon name="Bell" />
        </button>
      </header>
      <div class="content"><slot /></div>
    </main>
  </div>
</template>
<style scoped>
.portal {
  display: grid;
  grid-template-columns: 252px 1fr;
  min-height: 100vh;
}
aside {
  position: sticky;
  top: 0;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  padding: 15px 12px 0;
  background: #f6f6f6;
  box-shadow: inset -1px 0 var(--line);
  overflow: auto;
}
.brand {
  margin-left: 12px;
}
nav {
  margin: 47px 0 32px;
  display: grid;
  gap: 4px;
}
nav a,
.help,
.search,
header,
footer {
  display: flex;
  align-items: center;
}
nav a,
.help {
  padding: 0 12px;
  height: 36px;
  gap: 10px;
  border-radius: 8px;
  color: #323336;
}
nav a:hover,
.help:hover {
  background: #eee;
}
nav a[aria-current] {
  color: #191a1b;
  background: #e7e7e8;
  font-weight: 600;
}
nav svg,
.help,
footer small,
footer button,
header {
  color: var(--muted);
}
nav [aria-current] svg {
  color: inherit;
}
hr {
  border: 0;
  height: 1px;
  background: var(--line);
  margin: 10px 12px 9px;
}
.help {
  margin-top: auto;
  min-height: 36px;
}
footer {
  margin: 22px 8px 0;
  min-height: 100px;
  border-top: 1px solid var(--line);
  gap: 12px;
  font-size: 14px;
  font-weight: 500;
}
footer span {
  display: grid;
  place-items: center;
  background: #f0f0f1;
  border-radius: 50%;
  width: 36px;
  height: 36px;
  font-size: 13px;
}
footer small {
  display: block;
  margin-top: 6px;
  font-size: 13px;
  font-weight: 400;
}
footer button {
  margin-left: auto;
}
main {
  min-width: 1188px;
}
header {
  height: 65px;
  padding: 0 50px 0 32px;
  border-bottom: 1px solid var(--line);
  gap: 15px;
  font-size: 14px;
}
header span {
  width: 112px;
}
header b {
  color: #191a1b;
  font-weight: 500;
}
.search {
  margin-left: auto;
  background: #fff;
  width: 248px;
  border-radius: 8px;
  height: 40px;
  box-shadow: inset 0 0 0 1px var(--line);
  gap: 10px;
  padding: 0 12px;
}
.search small {
  margin-left: auto;
  background: #fafafa;
  border: 1px solid var(--line);
  border-radius: 4px;
  padding: 2px 6px;
  font-weight: 500;
}
.bell {
  margin-left: 21px;
  position: relative;
  color: #191a1b;
}
.bell:after {
  content: '';
  position: absolute;
  right: -2px;
  top: -3px;
  width: 6px;
  height: 6px;
  background: #191a1b;
  border-radius: 50%;
}
.content {
  margin: 31px 44px 0 32px;
}
</style>
