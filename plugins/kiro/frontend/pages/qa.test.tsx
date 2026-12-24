import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ComponentType } from 'react'

import type { QaQuestion, QaRow, SpecDetail } from '../api'
import { withWebChat } from '../host/web-chat'
import { QaPage, qaLoader, QaSpecPage, qaSpecLoader } from './qa'
import { SpecPage, specLoader } from './spec'
import { waitForPass } from '../test/waits'
import { formatUpdated } from '@/lib/format'
import { setTabHidden } from '@/test/browser'
import { fetchRoutes, pending, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown, status = 200) => handlers.set(key, () => Response.json(data, { status }))
const bodies = (url: string) => fetchMock.mock.calls
  .filter(([path, init]) => path === url && init?.body).map(([, init]) => JSON.parse(String(init?.body)) as unknown)

const LIST = 'GET /api/plugins/kiro/projects/alpha/qa'
const BASE = '/api/plugins/kiro/projects/alpha/specs/cart'
const MESSAGES = '/api/sessions/s-1/messages'
const row = (overrides: Partial<QaRow>): QaRow => ({ name: 'cart', unanswered: 0, total: 3, updated_at: 1_700_000_000, work: null, ...overrides })
const WORK = { session: 'a-1', title: 'j', worktree: true }
const detail = (overrides: Partial<SpecDetail> = {}): SpecDetail => ({
  name: 'cart', phase: 'tasks-generated', approvals: { requirements: true, design: true, tasks: true },
  tasks: { state: 'counted', done: 1, total: 2 }, updated_at: 1_700_000_000, change_size: null, work: null,
  waits: { approval: false, questions: ['Q-01'] }, archived_at: null, documents: ['requirements.md', 'qa'],
  baseline_reflected: [], requirements_rev: 'rev-1', revision: null, ...overrides,
})
const question: QaQuestion = {
  kind: 'question', id: 'Q-01', title: '保存先', status: '未回答', select: null, background: '', question: 'どこに保存しますか', why: '',
  choices: [], recommendation: '', answer: '', conclusion: '', history: [], rev: '1',
}
const record = (questions: QaQuestion[]) => ({ path: '.kiro/specs/cart/qa', interview: null, interview_problems: [], questions })

let router: ReturnType<typeof createMemoryRouter>
async function open(path: string, wrap: (Page: ComponentType) => ComponentType = withWebChat) {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project/qa', Component: wrap(QaPage), loader: qaLoader },
      { path: '/projects/:project/qa/:spec', Component: wrap(QaSpecPage), loader: qaSpecLoader },
      { path: '/projects/:project/specs/:spec/:doc', Component: wrap(SpecPage), loader: specLoader },
      { path: '*', element: <p>ほかの画面</p> },
    ], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
  await act(async () => {})
}
const click = async (element: HTMLElement) => { await act(async () => { fireEvent.click(element) }); await act(async () => {}) }
const answer = async (text: string) => {
  const saved = { ...question, status: '回答済' as const, answer: text, rev: '2' }
  json(`PUT ${BASE}/qa/answers/Q-01`, saved)
  fireEvent.change(screen.getByRole('textbox', { name: 'Q-01 の回答' }), { target: { value: text } })
  json(`GET ${BASE}/qa`, record([saved]))
  await click(screen.getByRole('button', { name: '回答を送信' }))
}

beforeEach(() => {
  server.use(fetchRoutes(fetchMock))
  json(LIST, { specs: [row({ unanswered: 1 })] })
  json(`GET ${BASE}`, detail())
  json(`GET ${BASE}/qa`, record([question]))
  json(`GET ${BASE}/owner`, { owner: { agent: 's-1', name: 'カートを作る', ended: false, orchestrating: true } })
  json('GET /api/projects/alpha/running', { running: false })
  json('GET /api/chat/options', { models: [], default_model: 'opus', efforts: [], default_effort: 'high' })
  json('GET /api/sessions/s-1/model', { model: 'opus', effort: 'high' })
  json(`POST ${MESSAGES}`, { session_id: 's-1', item_id: 'i', after: 1 })
})
afterEach(() => {
  cleanup()
  router?.dispose()
  localStorage.clear()
  handlers.clear()
  fetchMock.mockClear()
  vi.useRealTimers()
})

it('受け取った順に、名前・未回答の数・更新日時を出し、作業用フォルダのスペックはその写しを開く', async () => {
  json(LIST, { specs: [
    row({ name: 'shop', unanswered: 2, total: 5, updated_at: 1_700_000_100, work: WORK }),
    row({ name: 'cart', updated_at: 1_700_000_200 }),
    row({ name: 'main-only', updated_at: 1_700_000_050, work: { ...WORK, worktree: false } }),
  ] })
  await open('/projects/alpha/qa')
  expect(screen.getByRole('heading', { level: 1, name: 'QA' })).toBeVisible()
  const links = screen.getAllByRole('link')
  expect(links.map((link) => link.getAttribute('href')))
    .toEqual(['/projects/alpha/qa/shop?agent=a-1', '/projects/alpha/qa/cart', '/projects/alpha/qa/main-only'])
  expect(links[0]).toHaveTextContent(`shop未回答 2 件全 5 件更新 ${formatUpdated(1_700_000_100)}`)
  expect(links[1]).toHaveTextContent(`cart未回答 0 件全 3 件更新 ${formatUpdated(1_700_000_200)}`)
})

it('QA が 1 つも無いとき、無いことを示す文言を出す', async () => {
  json(LIST, { specs: [] })
  await open('/projects/alpha/qa')
  expect(screen.getByText('QA はありません')).toBeVisible()
})

it.each(['/projects/nope/qa', '/projects/alpha/qa/nope'])('プロジェクトやスペックが無ければ (%s)、「見つかりません」を出す', async (path) => {
  json('GET /api/plugins/kiro/projects/nope/qa', { detail: 'Not found' }, 404)
  json('GET /api/plugins/kiro/projects/alpha/specs/nope', { detail: 'Not found' }, 404)
  await open(path)
  expect(screen.getByText('見つかりません')).toBeVisible()
})

it('一覧から選んで答え、送信すると、進めている会話へ通知し、画面は移らない', async () => {
  await open('/projects/alpha/qa')
  await click(screen.getByRole('link', { name: /^cart/ }))
  expect(router.state.location.pathname).toBe('/projects/alpha/qa/cart')
  expect(screen.getByRole('heading', { level: 1, name: 'cart の QA' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペックを開く' })).toHaveAttribute('href', '/projects/alpha/specs/cart')
  await answer('ファイルに保存する')
  expect(bodies(`${BASE}/qa/answers/Q-01`)).toEqual([{ answer: 'ファイルに保存する', selected: null, base_rev: '1' }])
  expect(bodies(MESSAGES)).toMatchObject([{ message: '続き: cart' }])
  expect(screen.getByText(/送信しました/)).toHaveTextContent('カートを作る')
  expect(router.state.location.pathname).toBe('/projects/alpha/qa/cart')
})

it('別のフォルダで作業中なら、回答欄の代わりに、作業中のスペックへのリンクを出す', async () => {
  json(`GET ${BASE}`, detail({ work: WORK }))
  await open('/projects/alpha/qa/cart')
  expect(screen.getByRole('link', { name: '作業中のスペックを開く' })).toHaveAttribute('href', '/projects/alpha/qa/cart?agent=a-1')
  expect(screen.queryByRole('textbox')).toBeNull()
})

it.each([
  { from: '本体', to: '作業用フォルダ', query: '', work: WORK, href: '/projects/alpha/qa/cart?agent=a-1' },
  { from: '作業用フォルダ', to: '本体', query: '?agent=a-1', work: null, href: '/projects/alpha/qa/cart' },
])('開いたあとに作業の場所が変わっていたら ($from → $to )、回答は保存されず、作業中のスペックへのリンクを出す', async ({ query, work, href }) => {
  const save = `${BASE}/qa/answers/Q-01${query}`
  json(`GET ${BASE}${query}`, detail({ work: query ? WORK : null }))
  json(`GET ${BASE}/qa${query}`, record([question]))
  json(`GET ${BASE}/owner${query}`, { owner: null })
  json('GET /api/sessions/a-1/info', { project: 'alpha', worktree: { path: '/w', branch: 'agent/a', exists: true }, ended: false, archived_at: null, blocked: null })
  await open(`/projects/alpha/qa/cart${query}`)
  json(`GET ${BASE}${query}`, detail({ work }))
  json(`PUT ${save}`, { detail: 'moved' }, 409)
  fireEvent.change(screen.getByRole('textbox', { name: 'Q-01 の回答' }), { target: { value: '答え' } })
  await act(async () => { fireEvent.blur(screen.getByRole('textbox', { name: 'Q-01 の回答' })) })
  await waitForPass(() => expect(screen.getByRole('link', { name: '作業中のスペックを開く' })).toHaveAttribute('href', href))
  expect(screen.getByText(/回答を記録できませんでした/)).toBeVisible()
  expect(bodies(MESSAGES)).toEqual([])
  // 元の場所に戻って保存できたら、リンクを消す
  json(`PUT ${save}`, { ...question, status: '回答済', answer: '答え 2', rev: '2' })
  fireEvent.change(screen.getByRole('textbox', { name: 'Q-01 の回答' }), { target: { value: '答え 2' } })
  await act(async () => { fireEvent.blur(screen.getByRole('textbox', { name: 'Q-01 の回答' })) })
  await waitForPass(() => expect(screen.queryByRole('link', { name: '作業中のスペックを開く' })).toBeNull())
})

it('担当が作業用フォルダで動いているスペックを ?agent= 付きで開いて答えると、作業用フォルダの記録に保存し、担当の会話へ送り、画面は移らない', async () => {
  const query = '?agent=a-1'
  json(`GET ${BASE}${query}`, detail({ work: WORK }))
  json(`GET ${BASE}/qa${query}`, record([question]))
  json(`GET ${BASE}/owner${query}`, { owner: { agent: 'a-1', name: '担当の会話', ended: false, orchestrating: false } })
  json('GET /api/sessions/a-1/info', { project: 'alpha', worktree: { path: '/w', branch: 'agent/a', exists: true }, ended: false, archived_at: null, blocked: null })
  json('GET /api/sessions/a-1/model', { model: 'opus', effort: 'high' })
  json('POST /api/sessions/a-1/messages', { session_id: 'a-1', item_id: 'i', after: 1 })
  await open(`/projects/alpha/qa/cart${query}`)

  const saved = { ...question, status: '回答済' as const, answer: 'ファイルに保存する', rev: '2' }
  json(`PUT ${BASE}/qa/answers/Q-01${query}`, saved)
  json(`GET ${BASE}/qa${query}`, record([saved]))
  fireEvent.change(screen.getByRole('textbox', { name: 'Q-01 の回答' }), { target: { value: 'ファイルに保存する' } })
  await click(screen.getByRole('button', { name: '回答を送信' }))

  expect(await screen.findByText(/送信しました/)).toHaveTextContent('担当の会話')
  expect(bodies(`${BASE}/qa/answers/Q-01${query}`)).toEqual([{ answer: 'ファイルに保存する', selected: null, base_rev: '1' }])
  expect(bodies('/api/sessions/a-1/messages')).toMatchObject([{ message: 'QA ファイルに回答しました: .kiro/specs/cart/qa\n- 回答: Q-01' }])
  expect(bodies(MESSAGES)).toEqual([])
  expect(router.state.location.pathname + router.state.location.search).toBe(`/projects/alpha/qa/cart${query}`)
})

it('会話の仕組みが無い環境では、回答の保存だけを行い、会話の部品を出さない', async () => {
  await open('/projects/alpha/qa/cart', (Page) => Page)
  expect(screen.queryByText(/会話/)).toBeNull()
  await answer('答え')
  expect(within(screen.getByRole('group', { name: '回答の送信' })).getByRole('status')).toHaveTextContent('記録しました')
  expect(bodies(`${BASE}/qa/answers/Q-01`)).toHaveLength(1)
  expect(fetchMock.mock.calls.filter(([url]) => !url.startsWith(BASE))).toEqual([])
})

// --- QA に答える画面とスペックの画面で同じ動き ---

const second: QaQuestion = { ...question, id: 'Q-02', title: '認証', question: '認証は要りますか' }
const SCREENS = [['QA に答える画面', '/projects/alpha/qa/cart'], ['スペックの画面', '/projects/alpha/specs/cart/qa']] as const

describe.each(SCREENS)('%s の表示と回答', (_name, path) => {
  const card = (title: string) => screen.getByRole('article', { name: title })

  it('質問の文章を、会話の返事と同じく、見出し・箇条書き・表にして出す', async () => {
    json(`GET ${BASE}/qa`, record([{ ...question, question: '## 比べる物\n\n- 速さ\n- 費用\n\n| 案 | 費用 |\n| --- | --- |\n| S3 | 安い |\n' }]))
    await open(path)
    const item = within(card('Q-01 保存先'))
    expect(item.getByRole('heading', { name: '比べる物' })).toBeVisible()
    expect(item.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['速さ', '費用'])
    expect(within(item.getByRole('table')).getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['案', '費用'])
    expect(within(item.getByRole('table')).getByRole('cell', { name: '安い' })).toBeVisible()
    // 幅の広い表は、その枠の中で横にスクロールする
    expect(item.getByRole('table').parentElement).toHaveClass('overflow-x-auto')
  })

  it('状況を文字と見た目の両方で見分けられるように出し、取り下げた質問には取り下げた理由を出す', async () => {
    const statuses = ['未回答', '回答済', '回答済(変更)', '確定', '取り下げ'] as const
    json(`GET ${BASE}/qa`, record(statuses.map((status, i) => ({
      ...question, id: `Q-0${i + 1}`, title: `件名 ${i + 1}`, status,
      history: status === '取り下げ' ? [{ date: '2026-12-01', note: '前提が変わったため取り下げ' }] : [],
    }))))
    await open(path)
    const shown = statuses.map((status, i) =>
      within(card(`Q-0${i + 1} 件名 ${i + 1}`)).getByText(status, { selector: '[data-status]' }).dataset.status)
    expect(new Set(shown).size).toBe(5)
    // 取り下げた質問は閉じて出るので、開いて理由を見る。回答欄は出さない
    const withdrawn = within(card('Q-05 件名 5'))
    await click(withdrawn.getByRole('button', { name: 'Q-05 件名 5' }))
    expect(withdrawn.getByText(/前提が変わったため取り下げ/)).toBeVisible()
    expect(withdrawn.queryByRole('textbox')).toBeNull()
  })

  const failures = [
    [422, { detail: 'Q-01 is withdrawn' }, 'Q-01 is withdrawn'],
    [422, { detail: [{ type: 'string_too_long', loc: ['body', 'answer'], msg: 'too long', ctx: { max_length: 20000 } }] }, '回答が長すぎます(20000 文字まで)'],
    [422, { detail: [{ type: 'missing', loc: ['body', 'base_rev'], msg: 'Field required' }] }, 'Field required'],
    [404, { detail: 'QA file not found' }, 'QA file not found'],
    // 中継のサーバーが返すような、JSON でない本文
    [500, 'oops', '失敗しました (500)'],
  ] as const
  it.each(failures)('回答を保存できなければ (%i、%j)、書いた回答を残して理由を出す', async (status, body, reason) => {
    await open(path)
    handlers.set(`PUT ${BASE}/qa/answers/Q-01`, () => typeof body === 'string' ? new Response(body, { status }) : Response.json(body, { status }))
    const box = screen.getByRole('textbox', { name: 'Q-01 の回答' })
    fireEvent.change(box, { target: { value: '答え' } })
    await act(async () => { fireEvent.blur(box) })
    expect(await within(card('Q-01 保存先')).findByText((text) => text.includes(reason))).toBeVisible()
    expect(box).toHaveValue('答え')
    // 画面を離れるときの保存し直しが届くまで待ち、次の試験の記録に混ぜない
    cleanup()
    await waitForPass(() => expect(bodies(`${BASE}/qa/answers/Q-01`)).toHaveLength(2))
  })

  it.each([
    { where: '同じスペックの作業用フォルダの写し', project: 'alpha', query: '?agent=a-1', work: WORK },
    { where: '別のプロジェクトの同じ名前のスペック', project: 'beta', query: '', work: null },
  ])('$where へ移ると、書きかけは元の記録に保存し、移った先の回答欄には持ち込まない', async ({ project, query, work }) => {
    const there = `/api/plugins/kiro/projects/${project}/specs/cart`
    json(`GET ${there}${query}`, detail({ work }))
    json(`GET ${there}/qa${query}`, record([{ ...question, status: '回答済', answer: '移った先の回答' }]))
    json(`GET ${there}/owner${query}`, { owner: null })
    json(`GET /api/projects/${project}/running`, { running: false })
    json('GET /api/sessions/a-1/info', { project: 'alpha', worktree: null, ended: false, archived_at: null, blocked: null })
    json(`PUT ${BASE}/qa/answers/Q-01`, { ...question, status: '回答済', answer: '元の書きかけ', rev: '2' })
    await open(path)
    fireEvent.change(screen.getByRole('textbox', { name: 'Q-01 の回答' }), { target: { value: '元の書きかけ' } })
    await act(async () => { await router.navigate(path.replace('alpha', project) + query) })
    await waitForPass(() => expect(screen.getByRole('textbox', { name: 'Q-01 の回答' })).toHaveValue('移った先の回答'))
    await waitForPass(() => expect(bodies(`${BASE}/qa/answers/Q-01`)).toEqual([{ answer: '元の書きかけ', selected: null, base_rev: '1' }]))
    expect(bodies(`${there}/qa/answers/Q-01${query}`)).toEqual([])
  })

  it('エージェントの作業中も、回答を保存して送信でき、担当の会話に送られる', async () => {
    json('GET /api/projects/alpha/running', { running: true })
    await open(path)
    expect(screen.queryByText('エージェントの作業中です')).toBeNull()
    expect(screen.getByRole('textbox', { name: 'Q-01 の回答' })).toBeEnabled()
    await answer('ファイルに保存する')
    await waitForPass(() => expect(bodies(MESSAGES)).toMatchObject([{ message: '続き: cart' }]))
    expect(bodies(`${BASE}/qa/answers/Q-01`)).toEqual([{ answer: 'ファイルに保存する', selected: null, base_rev: '1' }])
    expect(await screen.findByText(/送信しました/)).toHaveTextContent('カートを作る')
    expect(router.state.location.pathname).toBe(path)
  })
})

describe.each(SCREENS)('%s の読み直し', (_name, path) => {
  const QA = `GET ${BASE}/qa`
  const reads = () => fetchMock.mock.calls.filter(([url, init]) => url === `${BASE}/qa` && init?.method === 'GET').length
  /** 時計を進め、届いた応答を画面が当て終わるまで待つ */
  const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
  const card = (title: string) => screen.getByRole('article', { name: title })
  const field = (id: string) => screen.getByRole('textbox', { name: `${id} の回答` })
  const list = () => screen.getByRole('navigation', { name: '質問の一覧' })
  const write = (id: string, value: string) => { fireEvent.change(field(id), { target: { value } }) }
  /** 回答を書いて、欄を離れて保存する */
  const save = async (id: string, value: string) => {
    write(id, value)
    await act(async () => { fireEvent.blur(field(id)) })
    await pass(0)
  }
  const saved: QaQuestion = { ...question, status: '回答済', answer: '答え', rev: '2' }

  beforeEach(async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    json('GET /api/projects/alpha/running', { running: true })
    json(`PUT ${BASE}/qa/answers/Q-01`, saved)
    await open(path)
    expect(reads()).toBe(1)
  })

  it('エージェントの作業中に足された質問が、操作しなくても一覧と本文に出る。書きかけの回答と「保存しました」は残る', async () => {
    json(QA, record([saved, second]))
    await save('Q-01', '答え')
    await pass(2000)
    expect(within(list()).getByRole('button', { name: /Q-02/ })).toBeVisible()
    expect(within(card('Q-02 認証')).getByText('認証は要りますか')).toBeVisible()
    expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeVisible()

    write('Q-02', '書きかけ')
    json(QA, record([saved, second, { ...question, id: 'Q-03', title: '画面' }]))
    // 書きかけの自動の保存は、まだ終わらない
    handlers.set(`PUT ${BASE}/qa/answers/Q-02`, () => new Promise(() => {}))
    await pass(2000)
    expect(card('Q-03 画面')).toBeVisible()
    expect(field('Q-02')).toHaveValue('書きかけ')
    expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeVisible()
  })

  it('読んだ内容が同じなら、「保存しました」の表示も質問の開け閉めも変わらない', async () => {
    json(QA, record([saved]))
    await save('Q-01', '答え')
    const heading = within(card('Q-01 保存先')).getByRole('button', { name: 'Q-01 保存先' })
    fireEvent.click(heading)
    expect(heading).toHaveAttribute('aria-expanded', 'false')
    await pass(2000)
    await pass(2000)
    expect(reads()).toBe(3)
    expect(heading).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(heading)
    expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeVisible()
  })

  it('読めなかったら表示中の質問を残し、次の読み直しで最新にする', async () => {
    json(QA, { detail: 'down' }, 500)
    await pass(2000)
    expect(reads()).toBe(2)
    expect(card('Q-01 保存先')).toBeVisible()
    expect(screen.queryByText('QA の記録を読み込めませんでした')).toBeNull()
    json(QA, record([question, second]))
    await pass(2000)
    expect(card('Q-02 認証')).toBeVisible()
  })

  it('書いている途中の質問をほかの書き手が変えたら、書きかけを残し、保存のときにどちらを残すかを選べる', async () => {
    write('Q-01', '書きかけ')
    const theirs: QaQuestion = { ...question, status: '回答済', answer: 'ほかの回答', rev: '9' }
    json(QA, record([theirs]))
    json(`PUT ${BASE}/qa/answers/Q-01`, { detail: 'conflict', current: theirs }, 409)
    // 保存の待ち (800 ms) が先に来ないよう、書き続ける
    await pass(700)
    write('Q-01', '書きかけの')
    await pass(700)
    write('Q-01', '書きかけの続き')
    await pass(600)
    expect(within(card('Q-01 保存先')).getByText('回答済', { selector: '[data-status]' })).toBeVisible()
    expect(field('Q-01')).toHaveValue('書きかけの続き')
    await act(async () => { fireEvent.blur(field('Q-01')) })
    await pass(0)
    expect(bodies(`${BASE}/qa/answers/Q-01`)).toEqual([{ answer: '書きかけの続き', selected: null, base_rev: '1' }])
    expect(within(card('Q-01 保存先')).getByRole('group', { name: 'どちらを残しますか' })).toBeVisible()
    expect(field('Q-01')).toHaveValue('書きかけの続き')
  })

  it('前の読み直しが終わってから 2 秒待って次を読み、画面を離れたら止める', async () => {
    const slow = pending()
    handlers.set(QA, () => slow.wait())
    await pass(1999)
    expect(reads()).toBe(1)
    await pass(1)
    expect(reads()).toBe(2)
    // 応答が遅れている間は、次を読まない
    await pass(10_000)
    expect(reads()).toBe(2)
    await act(async () => { slow.release(Response.json(record([question]))) })
    await pass(1999)
    expect(reads()).toBe(2)
    await pass(1)
    expect(reads()).toBe(3)
    await act(async () => { slow.release(Response.json(record([question]))) })
    await act(async () => { await router.navigate('/elsewhere') })
    await pass(10_000)
    expect(reads()).toBe(3)
  })

  it('タブが隠れている間は読まず、見えるようになったらすぐ読む', async () => {
    await pass(2000)
    expect(reads()).toBe(2)
    setTabHidden(true)
    await pass(10_000)
    expect(reads()).toBe(2)
    json(QA, record([question, second]))
    setTabHidden(false)
    await pass(0)
    expect(reads()).toBe(3)
    expect(card('Q-02 認証')).toBeVisible()
    // 続きは、また 2 秒ごと
    await pass(1999)
    expect(reads()).toBe(3)
    await pass(1)
    expect(reads()).toBe(4)
  })

  it('回答を保存している間に読んだ古い内容があとから届いても、保存前の内容に戻さない', async () => {
    const slow = pending()
    handlers.set(QA, () => slow.wait())
    await pass(2000)
    expect(slow.count).toBe(1)
    await save('Q-01', '答え')
    await act(async () => { slow.release(Response.json(record([question, second]))) })
    expect(card('Q-02 認証')).toBeVisible()
    expect(within(card('Q-01 保存先')).getByText('回答済', { selector: '[data-status]' })).toBeVisible()
    expect(field('Q-01')).toHaveValue('答え')
    expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeVisible()
  })

  it('食い違いの知らせが、もう読んだ内容より古い版で遅れて届いたら、次の読み直しで新しい内容にそろえる', async () => {
    const slow = pending()
    handlers.set(`PUT ${BASE}/qa/answers/Q-01`, () => slow.wait())
    json(QA, record([{ ...question, status: '回答済', answer: '新しい回答', rev: '3' }]))
    await save('Q-01', '書きかけ')
    await pass(2000)
    const current: QaQuestion = { ...question, status: '回答済', answer: '古い回答', rev: '2' }
    await act(async () => { slow.release(Response.json({ detail: 'conflict', current }, { status: 409 })) })
    const conflict = () => within(card('Q-01 保存先')).getByRole('group', { name: 'どちらを残しますか' })
    expect(conflict()).toHaveTextContent('古い回答')
    await pass(2000)
    expect(conflict()).toHaveTextContent('新しい回答')
    expect(field('Q-01')).toHaveValue('書きかけ')
  })

  it('送信の途中に読んだ古い内容があとから届いても、保存前の内容に戻さない', async () => {
    const slow = pending()
    handlers.set(QA, () => slow.wait())
    await pass(2000)
    expect(slow.count).toBe(1)
    write('Q-01', '答え')
    json(QA, record([saved]))
    await click(screen.getByRole('button', { name: '回答を送信' }))
    await pass(0)
    expect(screen.getByText(/送信しました/)).toBeVisible()
    await act(async () => { slow.release(Response.json(record([question]))) })
    expect(within(card('Q-01 保存先')).getByText('回答済', { selector: '[data-status]' })).toBeVisible()
    expect(field('Q-01')).toHaveValue('答え')
  })
})
