import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { createMemoryRouter, type RouteObject, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { VirtualTestingProvider } from '@/components/message-list'
import { TooltipProvider } from '@/components/ui/tooltip'
import type { ProjectPlugins } from '@/lib/api'
import { buildRegistry, registry } from '@/plugin-host/registry'
import { pluginRoutes } from '@/plugin-host/routes'
import { resetPlugins } from '@/plugin-host/state'
import { routes } from '@/router'
import { virtualTesting } from '@/test/virtual'
import manifest from '../plugin.json'
import type { ConversationKiro, QaCandidate } from './api'
import { REFETCH_DELAY_MS, resetConversationKiro } from './slots/conversation'
import plugin from './index'
import { fetchRoutes, type RouteInit, server, sseStream } from '@/test/msw'
import { installMedia } from '@/test/browser'

// 本体の会話の画面に、kiro の QA の口 (chat.panel) と画面を載せて確かめる。
// vitest の @plugins は見本を指すので、ここで kiro の口を取り込みに、kiro の画面を道筋に足す
const kiroRegistry = buildRegistry({ '/kiro/plugin.json': manifest }, { '/kiro/frontend/index.tsx': { default: plugin } })
const [root] = routes
const allRoutes: RouteObject[] = [{ ...root, index: false, children: [...root.children!, ...pluginRoutes(kiroRegistry)] }]

const stateUrl = '/api/sessions/abc/state'
const eventsUrl = '/api/sessions/abc/events?after=10&agents='
const summaryUrl = '/api/plugins/kiro/sessions/abc/summary'
/** 会話の要約。QA の記録があれば、未回答が 1 つある候補にする */
const summary = (qa: QaCandidate | null, specs: string[] = []): ConversationKiro => ({
  qa, qas: qa ? [qa] : [], specs, unanswered: qa ? qa.unanswered : null, orchestrating: false, worktree_agent: null,
})
const specsUrl = '/api/plugins/kiro/projects/alpha/specs'
const idle = { messages: [{ role: 'assistant', text: '前の応答' }], older: false, backlog: [], status: 'idle', working: false,
  inbox: [], tasks: [], capabilities: null, last_turn: null, after: 10 }
const bgTask = { task_id: 't1', kind: 'agent', description: '調べもの', status: 'running', started_at: 1, ended_at: null }

const kiro: ProjectPlugins = {
  plugins: [{ name: 'kiro', version: '1.0.0', label: 'スペック管理(kiro)', description: '', enabled: true }],
  visible: [
    { plugin: 'kiro', kind: 'slot', id: 'qa', slot: 'chat.panel', label: 'QA' },
    { plugin: 'kiro', kind: 'page', id: 'qa-spec', path: 'qa/:spec', title: 'QA' },
  ],
}
const qa: QaCandidate = {
  path: '.kiro/specs/demo/qa', folder: '.kiro/specs/demo/qa', revision: 1, name: 'demo', unanswered: 1, own: true, agent: null,
}
/** 担当の会話が作業用フォルダで動いているときの候補。同じ仕事の別の会話から見た形 */
const worktreeQa: QaCandidate = { ...qa, agent: 'w-1', own: false }
const record = {
  path: '.kiro/specs/demo/qa', interview: null, interview_problems: [], questions: [{
    kind: 'question', id: 'Q-01', title: '保存先', status: '未回答', select: null, background: '', question: '保存先はどこにしますか', why: '',
    choices: [], recommendation: '', answer: '', conclusion: '', history: [], rev: '1',
  }],
}
const spec = (name: string) => ({ name, phase: null, approvals: null, tasks: { state: 'none', done: 0, total: 0 }, updated_at: 1, change_size: null, archived_at: null })

const specUrl = `${specsUrl}/demo`
/** QA に答える画面の応答。agent があれば、その会話の作業用フォルダの写し */
function serveQaPage(agent: string | null) {
  const query = agent ? `?agent=${agent}` : ''
  json(`${specUrl}${query}`, {
    ...spec('demo'), documents: [], baseline_reflected: [], requirements_rev: 'r', revision: null, waits: { approval: false, questions: [] },
    work: agent ? { session: agent, title: '担当', worktree: true } : null,
  })
  json(`${specUrl}/qa${query}`, record)
  json(`${specUrl}/owner${query}`, { owner: null })
  json('/api/projects/alpha/running', { running: false })
  if (agent) json(`/api/sessions/${agent}/info`, { project: 'alpha', worktree: null, ended: false, archived_at: null, blocked: null })
}

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, _init?: RouteInit) => {
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler()
})
const json = (url: string, data: unknown) => handlers.set(url, () => Response.json(data))
const calls = (url: string) => fetchMock.mock.calls.filter(([u]) => u === url)

function screenWidth(wide: boolean) {
  installMedia(() => wide)
}

let router: ReturnType<typeof createMemoryRouter>
async function open(state: unknown = idle) {
  json(stateUrl, state)
  const stream = sseStream()
  handlers.set(eventsUrl, () => stream.response())
  await act(async () => {
    router = createMemoryRouter(allRoutes, { initialEntries: ['/chat/abc'] })
    render(
      <VirtualTestingProvider value={virtualTesting}>
        <TooltipProvider><RouterProvider router={router} /></TooltipProvider>
      </VirtualTestingProvider>,
    )
  })
  await act(async () => {})
  await act(async () => {})
  return stream
}

const panel = () => screen.queryByRole('complementary', { name: 'QA' })
// 狭い幅では行が畳まれるので、隠れている物も探す
const qaButtons = () => screen.queryAllByRole('link', { name: /^QA を開く/, hidden: true })
/** 狭い幅の、作業の一覧と一緒に畳まれたまとめの行 */
const folded = () => screen.getByRole('button', { name: /作業の一覧を開く$/ })
const specLinks = () => screen.queryAllByRole('link', { name: 'スペック: demo', hidden: true })

beforeEach(() => {
  resetPlugins()
  resetConversationKiro()
  registry.chatPanels.set('kiro/qa', plugin.chatPanels!.qa)
  localStorage.clear()
  sessionStorage.clear()
  server.use(fetchRoutes(fetchMock))
  json('/api/sessions', [{ session_id: 'abc', title: '会話', last_modified: 1, project: 'alpha' }])
  json('/api/usage', [])
  json('/api/runs', {})
  json('/api/health', { version: 'dev' })
  json('/api/projects', { projects: [{ name: 'alpha', label: null, branch: 'main', sessions: 1, last_modified: 1 }] })
  json('/api/chat/options', { models: [{ id: 'test', label: 'Test', efforts: ['high'] }], default_model: 'test', default_effort: 'high' })
  json('/api/sessions/abc/autocompact',
    { choice: 'auto', chosen: false, active: null, next: { choice: 'auto', tokens: 400_000, reason: null }, pending: false })
  json('/api/projects/alpha/plugins', kiro)
  json(summaryUrl, summary(qa, ['demo']))
  json(specsUrl, { specs: [spec('demo')] })
})
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
  registry.chatPanels.delete('kiro/qa')
  resetConversationKiro()
})

it.each([
  { width: 'PC', wide: true, where: 'プロジェクトのフォルダ', candidate: qa, href: '/projects/alpha/qa/demo' },
  { width: 'スマホ', wide: false, where: 'プロジェクトのフォルダ', candidate: qa, href: '/projects/alpha/qa/demo' },
  { width: 'PC', wide: true, where: '作業用フォルダ', candidate: worktreeQa, href: '/projects/alpha/qa/demo?agent=w-1' },
  { width: 'スマホ', wide: false, where: '作業用フォルダ', candidate: worktreeQa, href: '/projects/alpha/qa/demo?agent=w-1' },
])('$width の幅で QA のボタンを押すと、横のパネルを出さずに、QA に答える画面へ移って答えられる (担当は$where)', async ({ wide, candidate, href }) => {
  screenWidth(wide)
  json(summaryUrl, summary(candidate, ['demo']))
  serveQaPage(candidate.agent)
  await open()

  expect(panel()).toBeNull()
  expect(specLinks().map((link) => link.getAttribute('href'))).toEqual(['/projects/alpha/specs/demo'])
  expect(qaButtons()).toHaveLength(1)
  expect(qaButtons()[0]).toHaveAccessibleName('QA を開く(未回答 1)')
  expect(qaButtons()[0]).toHaveAttribute('href', href)

  await act(async () => { fireEvent.click(qaButtons()[0]) })
  expect(await screen.findByRole('textbox', { name: 'Q-01 の回答' })).toBeEnabled()
  expect(router.state.location.pathname + router.state.location.search).toBe(href)
  expect(screen.getByRole('heading', { level: 1, name: 'demo の QA' })).toBeVisible()
  expect(panel()).toBeNull()
})

it('狭い幅では、行が畳まれたまとめの行に「QA 未回答 n」と「スペック n」を並べる', async () => {
  screenWidth(false)
  await open({ ...idle, status: 'background', tasks: [bgTask] })

  expect(panel()).toBeNull()
  expect(folded()).toHaveTextContent(/^実行中の作業 1 件 · QA 未回答 1 · スペック 1$/)
})

it.each([
  { what: '未回答が無ければ「QA」とだけ出す', view: summary({ ...qa, unanswered: 0 }), text: /^実行中の作業 1 件 · QA$/ },
  { what: 'スペックが 2 つなら、その数を出す', view: summary({ ...qa, unanswered: 3 }, ['demo', 'auth']), text: /^実行中の作業 1 件 · QA 未回答 3 · スペック 2$/ },
  { what: 'QA の記録が無ければ、QA の文を出さない', view: summary(null, ['demo']), text: /^実行中の作業 1 件 · スペック 1$/ },
])('狭い幅のまとめの行: $what', async ({ view, text }) => {
  screenWidth(false)
  json(summaryUrl, view)
  json(specsUrl, { specs: [spec('demo'), spec('auth')] })
  await open({ ...idle, status: 'background', tasks: [bgTask] })
  expect(folded()).toHaveTextContent(text)
})

it('担当のスペックも QA の記録も無い会話では、行に何も出さない', async () => {
  screenWidth(true)
  json(summaryUrl, summary(null))
  await open()

  expect(panel()).toBeNull()
  expect(qaButtons()).toHaveLength(0)
  expect(specLinks()).toHaveLength(0)
  expect(calls(specsUrl)).toHaveLength(0)
})

/** 会話に出来事を 1 つ届け、決まった間を置いた取り直しまで進める */
async function arrive(stream: ReturnType<typeof sseStream>) {
  const before = calls(summaryUrl).length
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  try {
    await act(async () => stream.write({ seq: 11, type: 'user', text: '質問', image_count: 0, item_id: 'i1' }))
    expect(calls(summaryUrl)).toHaveLength(before)
    await act(async () => { await vi.advanceTimersByTimeAsync(REFETCH_DELAY_MS) })
  } finally {
    vi.useRealTimers()
  }
  await act(async () => {})
}

it('会話に出来事が届くと 400 ms 待って取り直し、書かれた QA の記録のボタンに、未回答の数を出す', async () => {
  screenWidth(true)
  json(summaryUrl, summary(null))
  const stream = await open({ ...idle, status: 'replying', working: true })
  expect(panel()).toBeNull()
  expect(calls(summaryUrl)).toHaveLength(1)

  json(summaryUrl, summary(qa))
  await arrive(stream)

  expect(calls(summaryUrl)).toHaveLength(2)
  expect(panel()).toBeNull()
  expect(qaButtons()).toHaveLength(1)
  expect(qaButtons()[0]).toHaveAccessibleName('QA を開く(未回答 1)')
})

it('会話に出来事が届いて QA の記録の未回答が増えると、狭い幅のまとめの行の数が変わり、パネルは出ない', async () => {
  screenWidth(false)
  json(summaryUrl, summary({ ...qa, unanswered: 0 }))
  const stream = await open({ ...idle, status: 'background', tasks: [bgTask] })
  expect(folded()).toHaveTextContent(/^実行中の作業 1 件 · QA$/)

  json(summaryUrl, summary({ ...qa, unanswered: 2, revision: 2 }))
  await arrive(stream)
  expect(folded()).toHaveTextContent(/^実行中の作業 1 件 · QA 未回答 2$/)
  expect(panel()).toBeNull()
})
