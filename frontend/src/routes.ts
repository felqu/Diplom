import { computed, ref } from 'vue'
import manifest from './design/routes.json'
import type { Route } from './model'

export const routes: Record<string, Route> = manifest as Record<string, Route>
const entries = Object.entries(routes)
const hash = ref(location.hash)
window.addEventListener('hashchange', () => (hash.value = location.hash))

function resolve(slug: string, overlay: boolean) {
  return entries.find(
    ([id, route]) =>
      Boolean(route.parent) === overlay && (route.slug === slug || id === slug),
  )?.[0]
}
const route = computed(() => {
  const [path, dialog] = hash.value.replace(/^#\/?/, '').split('/')
  if (path === 'screens') return { page: 'screens' }
  const page = path ? resolve(path, false) : '1'
  const overlay = dialog
    ? resolve(dialog, true)
    : !page
      ? resolve(path, true)
      : undefined
  return { page: page ?? (overlay && routes[overlay]?.parent) ?? '7', overlay }
})
export const page = computed(() => route.value.page)
export const overlay = computed(() => route.value.overlay)
export const current = computed(() => routes[page.value])
export function href(id: string, from?: string) {
  if (id === 'screens') return '#/screens'
  const target = routes[id]
  if (!target) return '#/not-found'
  const parent = target.parent && routes[from ?? target.parent]
  return '#/' + (parent ? parent.slug + '/' : '') + target.slug
}
export function go(id: string) {
  location.hash = href(id === 'close' ? page.value : id, page.value)
}
