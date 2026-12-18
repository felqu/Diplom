import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { preview } from 'vite'
import { chromium } from 'playwright-core'

const routes = JSON.parse(
  await readFile(new URL('../src/design/routes.json', import.meta.url), 'utf8'),
)
const server = await preview({ preview: { host: '127.0.0.1', port: 0 } })
let browser
try {
  browser = await chromium.launch({ channel: 'chrome' })
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } })
  page.setDefaultTimeout(5000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text())
  })
  await page.goto(server.resolvedUrls.local[0])
  await page.waitForSelector('h1')
  await page.evaluate(() => document.fonts.ready)
  async function visit(id) {
    const { parent, slug, title } = routes[id]
    const url = '#/' + (parent ? routes[parent].slug + '/' : '') + slug
    await page.evaluate((hash) => (location.hash = hash), url)
    await page.waitForFunction(
      (name) => document.title === name + ' · Мера',
      title,
    )
  }
  for (const [id, { parent }] of Object.entries(routes)) {
    await visit(id)
    const root = page.locator(parent ? 'dialog[open] > .grid' : 'main')
    assert.ok((await root.innerText()).trim(), id)
    const overflow = await root.locator('.copy,.btn').evaluateAll((nodes) =>
      nodes
        .filter((el) => {
          const bounds = el.getBoundingClientRect()
          const parent = el.parentElement.getBoundingClientRect()
          return (
            bounds.right > parent.right + 5 || bounds.bottom > parent.bottom + 6
          )
        })
        .map((el) => el.textContent),
    )
    assert.deepEqual(overflow, [], id)
  }
  console.log('Проверено экранов и состояний', Object.keys(routes).length)
  const click = async (name) =>
    page.getByRole('button', { name, exact: true }).first().click()
  const has = async (text) =>
    page.getByText(text, { exact: true }).first().waitFor()
  await visit(1)
  await click('Войти')
  await has('Обзор назначений')
  await click('Назначить тест')
  await click('Выбрать участников')
  await page.getByRole('dialog').getByText('Иван Соколов').click()
  await click('Добавить участников')
  await has('Иван Соколов')
  await visit(25)
  await page
    .getByText('Что нужно уточнить при оформлении возврата?', { exact: true })
    .first()
    .click()
  await has('Q-1247')
  await click('Открыть вопрос')
  await has('ID вопроса   Q-1247')
  await visit(32)
  await click('Предпросмотр')
  await click('Далее')
  await has('Выберите все подходящие ответы')
  await click('Далее')
  await page.locator('textarea').fill('Пример')
  await visit(9)
  await click('›')
  await has('8–14 из 14')
  await page.locator('input').first().fill('Иван')
  await has('1–1 из 1')
  await has('Иван Соколов')
  await click('Сбросить')
  await has('1–7 из 14')
  await click('Поиск ⌘ K')
  await page.getByRole('dialog').locator('input').fill('тест')
  await page.keyboard.press('Escape')
  await page.getByRole('dialog').waitFor({ state: 'hidden' })
  await visit(47)
  await click('Продолжить')
  await page.getByText('В течение 7 дней').click()
  await click('Ответить')
  await page.getByText('Состояние товара').click()
  await click('Ответить')
  await page.locator('textarea').fill('Ответ')
  await has('5 из 1 000')
  await click('Ответить')
  await has('Результат тестирования')
  await page.setViewportSize({ width: 390, height: 844 })
  for (const id of [1, 2, 3, 49, 'multi', 'free']) {
    await visit(id)
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      String(id),
    )
  }
  assert.deepEqual(errors, [])
  console.log('Сценарии трёх ролей проверены')
} finally {
  await browser?.close()
  await server.close()
}
