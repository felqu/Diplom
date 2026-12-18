<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { current, page, go, overlay, routes } from './routes'
import Access from './views/Access.vue'
import Directory from './views/Directory.vue'
import Quiz from './views/Quiz.vue'
import Screen from './components/Screen.vue'
import Portal from './components/Portal.vue'
const width = ref(window.innerWidth)
const resize = () => (width.value = window.innerWidth)
const scale = computed(() => Math.max(0.7, Math.min(1, width.value / 1440)))
const kind = computed(() =>
  overlay.value ? routes[overlay.value].category : '',
)
const popup = ref<HTMLDialogElement>()
let focus: HTMLElement | null = null
function shortcut(e: KeyboardEvent) {
  if (
    (e.metaKey || e.ctrlKey) &&
    e.key.toLowerCase() === 'k' &&
    current.value?.role
  ) {
    e.preventDefault()
    go('search')
  }
}
watch(page, () => window.scrollTo(0, 0))
watch(
  [page, overlay],
  async () => {
    document.title =
      (routes[overlay.value || page.value]?.title ?? 'Все экраны') + ' · Мера'
    if (!popup.value?.open) focus = document.activeElement as HTMLElement
    await nextTick()
    if (overlay.value) {
      popup.value?.showModal()
      popup.value?.querySelector<HTMLElement>('input,textarea')?.focus()
    } else {
      popup.value?.close()
      focus?.focus({ preventScroll: true })
    }
  },
  { immediate: true },
)
onMounted(() => {
  window.addEventListener('resize', resize)
  window.addEventListener('keydown', shortcut)
})
onUnmounted(() => {
  window.removeEventListener('resize', resize)
  window.removeEventListener('keydown', shortcut)
})
</script>
<template>
  <Directory v-if="page === 'screens'" />
  <Portal v-else-if="current.role" :style="{ zoom: scale }"
    ><Screen :id="page" :key="page"
  /></Portal>
  <Quiz
    v-else-if="['35', '49', 'multi', 'free'].includes(page)"
    :key="page === '35' ? 'preview' : 'attempt'"
  />
  <Access v-else :key="page" />
  <dialog
    ref="popup"
    :aria-label="overlay ? routes[overlay].title : undefined"
    :class="{
      panel: kind === 'Панель',
      toast: ['Подсказка', 'Уведомление'].includes(kind),
    }"
    @cancel.prevent="go('close')"
    @click.self="go('close')"
  >
    <Screen
      v-if="overlay"
      :key="overlay"
      :id="overlay"
      :style="{ zoom: scale }"
      @click.stop
    />
  </dialog>
</template>
<style>
dialog {
  border: none;
  background: transparent;
  border-radius: 16px;
  padding: 0;
  color: inherit;
  box-shadow: 0 6px 24px #1212141a;
  max-width: calc(100vw - 24px);
  max-height: calc(100dvh - 24px);
}
dialog::backdrop {
  background: #13131547;
}
dialog.panel,
dialog.toast {
  margin: min(10vh, 100px) min(2vw, 30px) auto auto;
  max-height: 88dvh;
}
dialog.toast::backdrop {
  background: transparent;
}
body:has(dialog[open]) {
  overflow: hidden;
}
</style>
