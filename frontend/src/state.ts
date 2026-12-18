import { reactive, ref, watch } from 'vue'
import { page, overlay, go, routes } from './routes'
import type { Block, Layout } from './model'
import {
  directory,
  questions,
  people,
  results,
  assignments,
} from './design/examples.json'

export const values = reactive<Record<string, string>>({})
export const chosen = ref([0, 1, 2, 3, 4, 5])
export const previewFrom = ref('36')
export const participants = ref([1, 6])
const pending = ref<number[]>([])
export const mandatory = ref([0, 2])
const index = reactive<Record<string, number>>({})
export const selected = reactive({
  account: 0,
  question: 0,
  attempt: 0,
  assignment: 0,
  remove: 0,
  draft: 0,
})
const keys = reactive<Record<string, number[]>>({})
const selections = reactive<Record<string, string>>({})
let picking = ''
watch(
  overlay,
  (id) => {
    if (id === 'participants') pending.value = [...participants.value]
    if (id === 'pickQuestions')
      pending.value = page.value === '33' ? [] : [...chosen.value]
    if (!id) picking = ''
  },
  { immediate: true },
)
function toggle(list: number[], n: number) {
  if (list.includes(n)) list.splice(list.indexOf(n), 1)
  else list.push(n)
}
export function setValue(key: string, v: string) {
  values[key] = v
  index[overlay.value || page.value] = 0
}
function reset(scope: string) {
  for (const key in values) if (key.startsWith(scope + '.')) delete values[key]
  index[overlay.value || page.value] = 0
}
function all(items: Block[]): Block[] {
  return items.flatMap((o) => [o, ...all(o.items ?? [])])
}
function texts(row: Block) {
  return all([row]).flatMap((o) => (o.text ? [o.text] : []))
}
function rowIndex(row: Block) {
  const action = all([row]).find((o) => o.action?.includes(':'))?.action
  return Number(action?.split(':')[1])
}
const scopes: Record<string, string> = {
  '9': 'usersFilter',
  '25': 'bank',
  '31': 'testsFilter',
  '38': 'assignFilter',
  '51': 'resultFilter',
  participants: 'peopleFilter',
  pickQuestions: 'pick',
}
function match(row: Block, scope: string) {
  const id = rowIndex(row)
  const fields = texts(row)
  const user = directory[id]
  const q = questions[id]
  const data =
    scope === 'usersFilter'
      ? user
      : scope === 'bank' || scope === 'pick'
        ? q
        : undefined
  const summary = [...fields, ...Object.values(data ?? {})]
    .join(' ')
    .toLowerCase()
  const date =
    user && scope === 'usersFilter'
      ? user.created
      : fields
          .find((x) => /^\d\d\.\d\d\.\d{4}$/.test(x))
          ?.split('.')
          .reverse()
          .join('-')
  return Object.entries(values).every(([key, v]) => {
    if (!key.startsWith(scope + '.') || !v) return true
    const n = Number(v.replace(',', '.'))
    switch (key.split('.')[1]) {
      case 'sort':
        return true
      case 'selected':
        return pending.value.includes(id)
      case 'since':
      case 'from':
        return !!date && date >= v
      case 'until':
      case 'to':
        return !!date && date <= v
      case 'minA':
        return q.a != null && q.a >= n
      case 'minB':
        return q.b != null && q.b >= n
      case 'maxB':
        return q.b != null && q.b <= n
      case 'ver':
        return String(q.ver) === v
      case 'scale':
        return (q.scale || 'Без калибровки') === v
      case 'period':
        return (
          results[id].started >=
          Date.parse('2026-12-17') - (v.includes('7') ? 7 : 30) * 86400000
        )
      case 'avail':
        return fields.includes('Уже назначен') === (v === 'Уже назначен')
      case 'grade':
        return fields.includes(v)
      default:
        return summary.includes(v.toLowerCase().trim())
    }
  })
}
function filtered(id: string, table: Block) {
  const rows = table.items!.filter((o) => o.row && match(o, scopes[id]))
  const sort = values['usersFilter.sort']
  if (id === '9' && sort)
    rows.sort((a, b) => {
      const x = directory[rowIndex(a)],
        y = directory[rowIndex(b)]
      return sort === 'По имени'
        ? x.name.localeCompare(y.name, 'ru')
        : x.created.localeCompare(y.created) *
            (sort === 'Сначала новые' ? -1 : 1)
    })
  return rows
}
function paginate(id: string, items: Block[]) {
  const table = items.find((o) => o.items?.some((i) => i.row))
  if (!table?.items || !scopes[id]) return
  const rows = filtered(id, table)
  const slots = [...new Set(table.items.filter((o) => o.row).map((o) => o.y))]
  const start = (index[id] || 0) * slots.length
  const visible = rows.slice(start, start + slots.length)
  table.items = table.items.filter(
    (o) => !o.row && o.y <= (slots[visible.length - 1] ?? 42),
  )
  visible.forEach((row, i) => table.items!.push({ ...row, y: slots[i] }))
  if (!visible.length)
    table.items.push({
      x: 0,
      y: 92,
      width: table.width,
      text: 'Ничего не найдено',
      align: 'center',
      color: '#616368',
    })
  for (const o of items) {
    if (o.text === '{count}')
      o.text = rows.length
        ? start + 1 + '–' + (start + visible.length) + ' из ' + rows.length
        : '0 из 0'
    if (o.action === 'prevPage' || o.action === 'nextPage') {
      const disabled =
        o.action === 'prevPage' ? !start : start + slots.length >= rows.length
      o.color = disabled ? '#EBECEE' : '#FFF'
      o.border = disabled ? undefined : '#CFD1D4'
      o.ink = disabled ? '#616368' : '#191A1B'
      if (disabled) delete o.action
    }
  }
}
function download(id: string, layout: Layout) {
  const table = layout.items.find((o) => o.items?.some((b) => b.row))
  if (!table) return
  const csv = filtered(id, table)
    .map((row) =>
      texts(row)
        .map((t) => '"' + t.replaceAll('"', '""') + '"')
        .join(';'),
    )
    .join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(
    new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }),
  )
  link.download = routes[id].title + '.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
function check(o: Block, checked: boolean) {
  o.color = checked ? '#191a1b' : '#fff'
  o.border = checked ? undefined : '#A9ACB0'
  o.items = checked
    ? [
        o.radius === 10
          ? { x: 6, y: 6, width: 8, height: 8, radius: 4, color: '#fff' }
          : { x: 1, y: 1, width: 18, height: 18, icon: 'Check', color: '#fff' },
      ]
    : undefined
}
function updateSelection(o: Block) {
  const [op, arg, pos] = (o.action ?? '').split(':')
  if (op === 'person' && o.items?.[0])
    check(o.items[0], pending.value.includes(+arg))
  if (op === 'pickQ') check(o, pending.value.includes(+arg))
  if (op === 'key' && keys[arg]) check(o, keys[arg].includes(+pos))
  if (op === 'filterSel' && o.width === 20)
    check(o, !!values[arg + '.selected'])
  if (op === 'peopleAll' && o.width === 20)
    check(
      o,
      pending.value.length ===
        people.filter((p) => p.status === 'Активен').length,
    )
  if (o.text?.startsWith('Выбрано '))
    o.text = o.text.replace(/\d+$/, String(pending.value.length))
}
function substitutions(id: string): Record<string, string> {
  const u = directory[selected.account]
  if (
    [
      '11',
      'userMenu',
      'blockedMenu',
      'blockUser',
      'unblock',
      'editUser',
      'reset',
      'deleteUser',
    ].includes(id)
  )
    return {
      'Олег Смирнов': u.name,
      'E-204': u.id,
      'o.smirnov@mera.ru': u.email,
      'o.smirnov@example.ru': u.email,
      Сотрудник: u.role,
      'Поддержка · линия 1': u.group,
      Активен: u.status,
      '10.09.2026  09:21':
        u.created.split('-').reverse().join('.') + '  ' + u.time,
    }
  if (id === '40') {
    const a = assignments[selected.assignment],
      person = people[a.person]
    return {
      'Назначение № 1042': 'Назначение № ' + a.no,
      'Олег Смирнов · E-204': person.name + ' · ' + person.id,
      'Поддержка · линия 1': a.group,
      'Не начато': a.status,
      '16.12.2026 10:00': a.from,
      '22.12.2026 18:00': a.until,
    }
  }
  if (id === '52' && selected.attempt) {
    const a = results[selected.attempt]
    return {
      'Стандарты сервиса   ·   Попытка 1':
        a.name + '   ·   Попытка ' + a.attempt,
      'Попытка № 1': 'Попытка № ' + a.attempt,
      Диагностика: a.verdict,
      '0,62': String(a.theta ?? '—').replace('.', ','),
      '0,34': String(a.se ?? '—').replace('.', ','),
    }
  }
  return {}
}
function bindQuestion(items: Block[]) {
  const q = questions[selected.question]
  const first = questions[0]
  const labels: Record<string, string> = {
    [first.text]: q.text,
    [first.topic]: q.topic,
    [first.kind]: q.kind,
    [first.criteria]: q.criteria,
    'Генерация ИИ': q.src,
    '1.24': String(q.a ?? '—'),
    '-0.42': String(q.b ?? '—'),
    '2026.12': q.scale || '—',
    'Редакция 3': 'Редакция ' + q.ver,
    'ID вопроса   Q-1248': 'ID вопроса   ' + q.id,
    'ID редакции   V-3642': 'ID редакции   ' + q.vid,
    'Номер версии   3': 'Номер версии   ' + q.ver,
  }
  let choice = 0
  for (const o of all(items)) {
    if (o.text && Object.hasOwn(labels, o.text)) o.text = labels[o.text]
    if (o.label === 'Выбрать') {
      o.radius = q.kind === 'Один вариант' ? 10 : 5
      check(o, Array.isArray(q.key) && q.key.includes(choice++))
    }
    if (o.label?.startsWith('Поле · Вариант') && o.items) {
      const n = Number(o.label.slice(-1)) - 1
      o.items[0].text = q.opts[n] ?? ''
    }
  }
  if (typeof q.key === 'string') {
    const editor = all(items).find((o) => o.label === 'Редакция вопроса')
    if (editor?.items) {
      editor.items = editor.items.filter((o) => o.y < 216 || o.y >= 430)
      editor.items.push(
        { x: 0, y: 216, text: 'Эталонный ответ', size: 14, weight: 500 },
        { x: 0, y: 256, width: 650, text: q.key },
      )
    }
  }
}
function bindDraft(o: Block) {
  const n = selected.draft
  const q = questions[[0, 1, 3, 4][n]]
  if (o.text === 'Вопрос 1 из 4') o.text = 'Вопрос ' + (n + 1) + ' из 4'
  if (o.field?.key.startsWith('generated.0.')) {
    const [, , key, pos] = o.field.key.split('.')
    o.field.key = o.field.key.replace('generated.0', 'generated.' + n)
    if (key === 'opts') o.field.value = q.opts[+pos]
    if (
      key === 'kind' ||
      key === 'text' ||
      key === 'topic' ||
      key === 'criteria'
    )
      o.field.value = q[key]
  }
  if (o.action?.startsWith('key:generated.0:')) {
    o.action = o.action.replace('generated.0', 'generated.' + n)
    o.radius = q.kind === 'Один вариант' ? 10 : 5
    check(
      o,
      Array.isArray(q.key) && q.key.includes(Number(o.action.split(':')[2])),
    )
  }
}
function bindBuilder(items: Block[]) {
  const summary = items.find((o) =>
    o.items?.some((t) => t.text === 'Калибровано'),
  )
  if (!summary?.items) return
  const list = chosen.value.map((i) => questions[i])
  const counts: Record<string, string> = {
    Вопросов: String(list.length),
    Тем: String(new Set(list.map((q) => q.topic)).size),
    Калибровано: list.filter((q) => q.scale).length + ' из ' + list.length,
  }
  for (const o of summary.items) {
    const label = summary.items.find((t) => t.x === o.x && t.y === 24)?.text
    if (label && counts[label] && o.y === 60) o.text = counts[label]
    if (o.x === 22 && o.y === 23 && values.testName)
      o.text = values.testName.slice(0, 25)
  }
}

export function prepare(id: string, layout: Layout) {
  const items = structuredClone(layout.items)
  paginate(id, items)
  if (id === '27') bindQuestion(items)
  if (['32', '34', '36'].includes(id)) bindBuilder(items)
  const replace = substitutions(id)
  if (id === 'assign') {
    replace['2'] = String(participants.value.length)
    if (values.until)
      replace['Сдать до   22.12.2026 18:00'] = 'Сдать до   ' + values.until
  }
  if (['participants', 'assign'].includes(id) && values.publishedTest)
    replace['Стандарты сервиса · v3'] = values.publishedTest
  for (const o of all(items)) {
    if (o.text && Object.hasOwn(replace, o.text)) o.text = replace[o.text]
    if (
      o.action &&
      o.label?.startsWith('Поле · ') &&
      selections[id + o.label]
    ) {
      const label = o.items?.find((x) => x.text)
      if (label) label.text = selections[id + o.label]
    }
    if (id === '23' || id === '24') bindDraft(o)
    if ((id === '25' || id === 'pickQuestions') && o.row && o.items) {
      o.items = o.items.filter((b) => b.action)
      if (rowIndex(o) === selected.question) {
        o.color = '#f1f2f3'
        o.items.unshift({
          x: 0,
          y: 0,
          width: 3,
          height: o.height,
          color: '#202123',
        })
      }
    }
    updateSelection(o)
  }
  if (id === 'search' && values['search.Запрос']) {
    const query = values['search.Запрос'].toLowerCase()
    const found = Object.entries(routes).filter(
      ([, r]) => !r.parent && r.title.toLowerCase().includes(query),
    )
    const links = items.filter((o) => o.items && o.action && o.height === 64)
    links.forEach((o, i) => {
      const match = found[i]
      if (!match) {
        items.splice(items.indexOf(o), 1)
        return
      }
      o.action = match[0]
      o.label = match[1].title
      const labels = o.items!.filter((x) => x.text)
      labels[0].text = match[1].title
      if (labels[1]) labels[1].text = match[1].category
    })
    if (!found.length)
      items.push({ x: 28, y: 220, text: 'Ничего не найдено', color: '#616368' })
  }
  return items
}
const shortcuts: Record<string, string> = {
  generate: '23',
  saveDraft: 'approved',
  saveQ: 'saved',
  calBack: '25',
  add: 'addOption',
  userAudit: '15',
  auditList: '15',
  auditDetail: 'event',
  log: 'event',
  service: '15',
  refreshAudit: 'online',
  pdf: 'download',
}
export function activate(o: Block, layout: Layout) {
  const action = o.action
  if (!action) return
  const [op, arg, pos] = action.split(':')
  const id = overlay.value || page.value
  const i = Number(arg)
  if (o.label?.startsWith('Поле · ')) picking = id + o.label
  if (op === 'close' && picking && !o.button && (o.label || o.text)) {
    selections[picking] =
      id === 'calendar' ? o.text + '.12.2026' : o.label || o.text || ''
    picking = ''
  }
  switch (op) {
    case 'assign':
      if (!participants.value.length) return go('required')
      break
    case 'generate':
      selected.draft = 0
      break
    case 'prevPage':
    case 'nextPage':
      index[id] = (index[id] || 0) + (op === 'prevPage' ? -1 : 1)
      return
    case 'reset':
      if (arg) return reset(arg)
      break
    case 'usersExport':
    case 'resultsExport':
      return download(id, layout)
    case 'user':
    case 'accountMenu':
      selected.account = i
      return go(
        op === 'user'
          ? '11'
          : directory[i].status === 'Активен'
            ? 'userMenu'
            : 'blockedMenu',
      )
    case 'stat':
      reset('assignFilter')
      setValue(
        'assignFilter.status',
        ['Не начато', 'В процессе', 'Завершено', 'Провалено'][i],
      )
      return go('38')
    case 'grade':
      reset('resultFilter')
      setValue('resultFilter.grade', ['Сдан', 'Не сдан', 'Диагностика'][i])
      return go('51')
    case 'attempt':
      selected.attempt = i
      return go('52')
    case 'assignment':
      selected.assignment = i
      return go('40')
    case 'test':
      values.testName = o.text ?? ''
      return go('36')
    case 'testMenu':
    case 'assignMenu':
      return go(op)
    case 'selectQ':
      selected.question = i
      return
    case 'qopen':
      selected.question = i
      return go('27')
    case 'source':
      if (i) return go(i === 1 ? 'byText' : 'byTopic')
      return
    case 'draftPrev':
    case 'draftNext':
      selected.draft = Math.max(
        0,
        Math.min(3, selected.draft + (op === 'draftNext' ? 1 : -1)),
      )
      return
    case 'key':
      if (values[arg + '.kind'] === 'Несколько вариантов')
        toggle((keys[arg] ??= [1]), +pos)
      else keys[arg] = [+pos]
      return
    case 'toggleCat':
      return go(page.value === '34' ? '32' : '34')
    case 'pickQ':
    case 'person':
      return toggle(pending.value, i)
    case 'clearPeople':
    case 'clearQuestions':
      pending.value = []
      return
    case 'peopleAll': {
      const table = layout.items.find((o) => o.items?.some((row) => row.row))
      if (table) {
        const ids = filtered(id, table)
          .filter((row) => row.action)
          .map(rowIndex)
        pending.value = ids.every((n) => pending.value.includes(n))
          ? pending.value.filter((n) => !ids.includes(n))
          : [...new Set([...pending.value, ...ids])]
      }
      return
    }
    case 'filterSel':
      return setValue(arg + '.selected', values[arg + '.selected'] ? '' : 'yes')
    case 'useQuestions':
      chosen.value = [...pending.value]
      return go(page.value === '33' ? '32' : 'close')
    case 'usePeople':
      participants.value = [...pending.value]
      return go('close')
    case 'removed':
      if (id === 'removeItem')
        chosen.value = chosen.value.filter((n) => n !== selected.remove)
      break
    case '35':
      if (!chosen.value.length) return go('few')
      previewFrom.value = page.value
      break
    case 'nextQ':
      return go(
        page.value === '49' ? 'multi' : page.value === 'multi' ? 'free' : '50',
      )
  }
  go(shortcuts[op] ?? action)
}
