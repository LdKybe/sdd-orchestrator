import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, useParams } from 'react-router'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { SpecScreensHostContext } from '../lib/host'
import { webChatHost } from '../host/web-chat'
import { SpecQa } from './spec-qa'
import type { QaBroken, QaChoice, QaQuestion, QaRecord, SpecOwner } from '../api'
import { answeredMessage } from '../lib/qa'
import { setTabHidden } from '@/test/browser'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

// スペックの画面の QA の枠。読み書きはプロジェクト単位の口を使う。プロジェクトの running の口は、作業が終わったときの読み直しの合図にだけ使う
const qaUrl = '/api/plugins/kiro/projects/proj/specs/demo/qa'
const answerUrl = (id: string) => `${qaUrl}/answers/${id}`
const runningUrl = '/api/projects/proj/running'
// 送り先は、そのスペックの担当の会話
const ownerUrl = (spec = 'demo') => `/api/plugins/kiro/projects/proj/specs/${spec}/owner`
// 送信は、送り先の会話へ送る (送り方は 1 つで、送り方の項目は送らない)
const messagesUrl = (id = 'writer-new') => `/api/sessions/${id}/messages`

const choice = (id: string, text: string, recommended = false, selected = false): QaChoice =>
  ({ id, text, recommended, selected })
/** 文章の項目のうち、ここで使わないものは空にする */
const blank = { background: '', why: '', recommendation: '', conclusion: '', history: [] }
const storage: QaQuestion = {
  kind: 'question', ...blank,
  id: 'Q-01', title: '保存先', status: '未回答', question: '保存先はどこにしますか', answer: '', rev: 'rev-Q-01',
  select: 'single', choices: [choice('A', 'S3'), choice('B', 'ローカルのディスク', true), choice('C', 'データベース')],
}
const auth: QaQuestion = {
  kind: 'question', ...blank,
  id: 'Q-02', title: '認証', status: '回答済', question: '認証は要りますか', answer: '要らない', rev: 'rev-Q-02',
  select: null, choices: [],
}
const doc: QaRecord = {
  path: '.kiro/specs/demo/qa',
  interview: { purpose: '冒頭の説明', how_to_answer: '答え方の説明', findings: [], assumptions: [] },
  interview_problems: [],
  questions: [storage, auth],
}

const owner = (agent: string, name: string, ended = false, orchestrating = false): { owner: SpecOwner } =>
  ({ owner: { agent, name, ended, orchestrating } })

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, _init?: RouteInit) => {
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler()
})
const calls = (url: string) => fetchMock.mock.calls.filter(([path]) => path === url)
const json = (url: string, data: unknown) => handlers.set(url, () => Response.json(data))
const running = (value: boolean) => json(runningUrl, { running: value })

// 作業の判定の間隔を数えるのは setTimeout だけ。応答の本文の読み取りが使うほかの時計は本物のままにする
const fakeTimers = () => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
const InWebChat = ({ children }: { children: ReactNode }) =>
  <SpecScreensHostContext value={webChatHost}>{children}</SpecScreensHostContext>
// 送ったあとに会話の画面へ移らないことを見るため、会話の画面と並べて router の下に置く
function Page() {
  const { spec } = useParams() as { spec: string }
  return <InWebChat><SpecQa project="proj" spec={spec} pathOf={() => '/'} /></InWebChat>
}
let router: ReturnType<typeof createMemoryRouter> | undefined
async function show() {
  let result!: ReturnType<typeof render>
  await act(async () => {
    router = createMemoryRouter([
      { path: '/specs/:spec', element: <Page /> },
      { path: '/chat/:id', element: <p>会話の画面</p> },
    ], { initialEntries: ['/specs/demo'] })
    result = render(<RouterProvider router={router} />)
  })
  return result
}
const card = (title: string) => screen.getByRole('article', { name: title })
const box = (title: string, id: string) =>
  within(card(title)).getByRole('checkbox', { name: new RegExp(`^${id}(\\s|$)`) })
const field = (id: string) => screen.getByRole('textbox', { name: `${id} の回答` })
const sendButton = () => screen.getByRole('button', { name: /回答を送信/ })
const working = () => screen.queryByText('エージェントの作業中です')
const sendBar = () => screen.getByRole('group', { name: '回答の送信' })
const sendBodies = () => calls(messagesUrl()).map(([, init]) => JSON.parse(String(init?.body)) as Record<string, unknown>)

beforeEach(() => {
  server.use(fetchRoutes(fetchMock))
  json(qaUrl, doc)
  running(false)
  json(ownerUrl(), owner('writer-new', '面談の会話'))
  json('/api/chat/options', {
    models: [{ id: 'sonnet', label: 'Sonnet', efforts: ['high'] }, { id: 'opus', label: 'Opus', efforts: ['low', 'high'] }],
    default_model: 'sonnet', efforts: ['high'], default_effort: 'high',
  })
  json(messagesUrl(), { session_id: 'writer-new', item_id: 'item-1', after: 10 })
})
afterEach(() => {
  cleanup()
  router?.dispose()
  router = undefined
  localStorage.clear()
  handlers.clear()
  fetchMock.mockClear()
  vi.useRealTimers()
})

it('開くと、プロジェクト単位の口で読んだ面談の項目と質問、回答欄を出す', async () => {
  await show()
  expect(calls(qaUrl)).toHaveLength(1)
  // 面談の説明は「インタビューについて」を開くと出る
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'インタビューについて' })) })
  expect(screen.getByRole('heading', { name: '目的' })).toBeInTheDocument()
  expect(screen.getByText('冒頭の説明')).toBeInTheDocument()
  expect(within(card('Q-01 保存先')).getByText('保存先はどこにしますか')).toBeInTheDocument()
  expect(box('Q-01 保存先', 'B')).toBeEnabled()
  expect(field('Q-01')).toBeEnabled()
  expect(field('Q-02')).toHaveValue('要らない')
  // 足元に数と送信のボタンを出す
  expect(screen.getByRole('group', { name: '回答の送信' })).toBeInTheDocument()
  expect(working()).toBeNull()
})

it('一覧を質問より前に出し、確定の質問は閉じ、答えが要る質問は開いて出す', async () => {
  json(qaUrl, { ...doc, questions: [storage, { ...auth, status: '確定' }] })
  await show()
  const list = screen.getByRole('navigation', { name: '質問の一覧' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(2)
  expect(list.compareDocumentPosition(card('Q-01 保存先')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const toggle = (title: string) => within(card(title)).getByRole('button', { name: title })
  expect(toggle('Q-01 保存先')).toHaveAttribute('aria-expanded', 'true')
  expect(toggle('Q-02 認証')).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('textbox', { name: 'Q-02 の回答' })).toBeNull()
  await act(async () => { fireEvent.click(toggle('Q-02 認証')) })
  expect(field('Q-02')).toHaveValue('要らない')
})

it('選択肢を選ぶと、プロジェクト単位の口にすぐ保存する', async () => {
  fakeTimers()
  await show()
  handlers.set(answerUrl('Q-01'), () => Response.json({ ...storage, status: '回答済', rev: 'rev-2',
    choices: storage.choices.map(c => ({ ...c, selected: c.id === 'B' })) }))
  await act(() => { fireEvent.click(box('Q-01 保存先', 'B')) })
  await wait(0)
  const puts = calls(answerUrl('Q-01'))
  expect(puts).toHaveLength(1)
  expect(puts[0][1]?.method).toBe('PUT')
  expect(JSON.parse(String(puts[0][1]?.body))).toEqual({ answer: '', selected: ['B'], base_rev: 'rev-Q-01' })
  expect(box('Q-01 保存先', 'B')).toBeChecked()
  expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeInTheDocument()
})

it('作業中の判定を 5 秒ごとに取り、外したら止める', async () => {
  fakeTimers()
  const { unmount } = await show()
  expect(calls(runningUrl)).toHaveLength(1)
  await wait(4999)
  expect(calls(runningUrl)).toHaveLength(1)
  await wait(1)
  expect(calls(runningUrl)).toHaveLength(2)
  await wait(5000)
  expect(calls(runningUrl)).toHaveLength(3)
  unmount()
  await wait(20000)
  expect(calls(runningUrl)).toHaveLength(3)
})

it('前の取得が終わるまで、次の取得を始めない', async () => {
  fakeTimers()
  let release!: () => void
  handlers.set(runningUrl, () => new Promise<Response>((resolve) => {
    release = () => resolve(Response.json({ running: false }))
  }))
  await show()
  expect(calls(runningUrl)).toHaveLength(1)
  await wait(15000)
  expect(calls(runningUrl)).toHaveLength(1)
  await act(async () => { release() })
  await wait(5000)
  expect(calls(runningUrl)).toHaveLength(2)
})

it('作業中も回答欄・保存・送信を使え、作業中の知らせを出さない', async () => {
  fakeTimers()
  running(true)
  await show()
  expect(working()).toBeNull()
  expect(box('Q-01 保存先', 'A')).toBeEnabled()
  expect(field('Q-01')).toBeEnabled()
  // 保存は作業中でも断られない
  handlers.set(answerUrl('Q-01'), () => Response.json({ ...storage, status: '回答済', rev: 'rev-2',
    choices: storage.choices.map(c => ({ ...c, selected: c.id === 'B' })) }))
  await act(() => { fireEvent.click(box('Q-01 保存先', 'B')) })
  await wait(0)
  expect(calls(answerUrl('Q-01'))).toHaveLength(1)
  expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeInTheDocument()
  // 送信も作業の終わりを待たずに、送り先の会話へ送る
  expect(sendButton()).toBeEnabled()
  await act(async () => { fireEvent.click(sendButton()) })
  await wait(0)
  expect(sendBodies()).toHaveLength(1)
  expect(sendBodies()[0]).not.toHaveProperty('priority')
  expect(router?.state.location.pathname).toBe('/specs/demo')
})

it('作業が終わると読み直して、エージェントが書き換えた内容を出す', async () => {
  fakeTimers()
  running(true)
  await show()
  // タブを隠して 2 秒ごとの読み直しを休ませ、作業の終わりの読み直しだけを見る
  setTabHidden(true)
  expect(calls(qaUrl)).toHaveLength(1)
  // 作業のあいだにエージェントがファイルを書き換えた
  json(qaUrl, { ...doc, questions: [{ ...storage, status: '確定', rev: 'rev-9',
    choices: storage.choices.map(c => ({ ...c, selected: c.id === 'A' })) }, auth] })
  // 作業が続いている間は読み直さない
  await wait(5000)
  expect(calls(qaUrl)).toHaveLength(1)
  running(false)
  await wait(5000)
  expect(calls(qaUrl)).toHaveLength(2)
  expect(within(card('Q-01 保存先')).getByText('確定', { selector: '[data-status]' })).toBeInTheDocument()
  // 確定に変わった質問は閉じるので、開いてから回答欄を見る
  await act(async () => { fireEvent.click(within(card('Q-01 保存先')).getByRole('button', { name: 'Q-01 保存先' })) })
  expect(box('Q-01 保存先', 'A')).toBeChecked()
})

it('作業の判定を取れなかったときは直前の値を保ち、作業の終わりと取り違えて読み直さない', async () => {
  fakeTimers()
  running(true)
  await show()
  setTabHidden(true)
  handlers.set(runningUrl, () => Response.json({ detail: 'down' }, { status: 500 }))
  await wait(5000)
  expect(calls(runningUrl)).toHaveLength(2)
  expect(calls(qaUrl)).toHaveLength(1)
  // 取れなくても取り続け、作業が終わったと分かったら読み直す
  running(false)
  await wait(5000)
  expect(calls(qaUrl)).toHaveLength(2)
})

it('読めなかったときは、共通の部品の知らせを出す', async () => {
  handlers.set(qaUrl, () => Response.json({ detail: 'not found' }, { status: 404 }))
  await show()
  expect(screen.getByText('QA の記録を読み込めませんでした')).toBeInTheDocument()
  expect(screen.queryByRole('article')).toBeNull()
})

it('読めない質問は、共通の部品で誤りとファイルの中身を出し、回答欄を出さない', async () => {
  const broken: QaBroken = {
    kind: 'broken', id: 'Q-02', file: 'Q-02.yaml', text: 'id: Q-02\nstatus: 保留中\n',
    problems: [{ file: 'Q-02.yaml', field: 'status', message: '状況の値が違います', severity: 'error' }],
  }
  json(qaUrl, { ...doc, questions: [storage, broken] })
  await show()
  const item = screen.getByRole('article', { name: 'Q-02' })
  expect(within(item).getByText('Q-02.yaml: status: 状況の値が違います')).toBeInTheDocument()
  expect(within(item).getByText(/status: 保留中/)).toBeInTheDocument()
  expect(within(item).queryByRole('textbox')).toBeNull()
})

it('送り先の会話 (スペックの担当の会話) の名前を、送る前から足元に出す', async () => {
  await show()
  expect(calls(ownerUrl())).toHaveLength(1)
  expect(within(sendBar()).getByText(/送り先:/)).toHaveTextContent('送り先: 面談の会話')
  expect(sendButton()).toBeEnabled()
})

it('送ると、送り先の会話に保存済みのモデル・effort・権限で送り、会話の画面に移らず、送れたことと送り先を足元に出す', async () => {
  localStorage.setItem('agent-chat:model', 'opus')
  localStorage.setItem('agent-chat:effort', 'low')
  localStorage.setItem('agent-chat:permission', 'accept_edits')
  await show()
  await act(async () => { fireEvent.click(sendButton()) })
  // 共通の部品の手順で読み直したあとに送る
  expect(calls(qaUrl)).toHaveLength(2)
  // 新しいターンの口 (/api/turns) ではなく、送り先の会話の送信の口に送る
  expect(calls('/api/turns')).toHaveLength(0)
  expect(sendBodies()).toEqual([{
    message: answeredMessage(doc.path, doc.questions), images: [],
    model: 'opus', effort: 'low', permission: 'accept_edits',
  }])
  expect(router?.state.location.pathname).toBe('/specs/demo')
  expect(screen.queryByText('会話の画面')).toBeNull()
  expect(screen.getByRole('group', { name: '回答の送信' })).toBeInTheDocument()
  // 送れたことは読み上げられる知らせで、送り先の行に替えて出す
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送信しました(送り先: 面談の会話)')
  expect(within(sendBar()).queryByText(/^送り先:/)).toBeNull()
})

it('送れたあとにもう一度押すと、前の「送信しました」を消し、送れなかったらそれを出す', async () => {
  await show()
  await act(async () => { fireEvent.click(sendButton()) })
  expect(router?.state.location.pathname).toBe('/specs/demo')
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送信しました(送り先: 面談の会話)')

  // 2 回目は応答を止めておき、押した直後の足元を見る
  let release!: (response: Response) => void
  handlers.set(messagesUrl(), () => new Promise<Response>((resolve) => { release = resolve }))
  await act(async () => { fireEvent.click(sendButton()) })
  expect(calls(messagesUrl())).toHaveLength(2)
  expect(within(sendBar()).queryByText(/送信しました/)).toBeNull()
  expect(within(sendBar()).getByText(/^送り先:/)).toHaveTextContent('送り先: 面談の会話')

  await act(async () => { release(Response.json({ detail: 'down' }, { status: 500 })) })
  expect(within(sendBar()).queryByText(/送信しました/)).toBeNull()
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送れませんでした')
  expect(sendButton()).toBeEnabled()
})

it('担当が無いときは送信を押せず、回答は保存されることと送れない理由を足元に出す', async () => {
  json(ownerUrl(), { owner: null })
  await show()
  expect(sendButton()).toBeDisabled()
  expect(within(sendBar()).getByText('このスペックの担当の会話が無いため、送れません。回答は保存されます。'))
    .toBeInTheDocument()
  expect(within(sendBar()).queryByText(/送り先:/)).toBeNull()
  // 回答欄は使える (保存だけは動く)
  expect(field('Q-01')).toBeEnabled()
})

it('担当が終了しているときは送信を押せず、回答は保存されることと送れない理由を足元に出す', async () => {
  json(ownerUrl(), owner('writer-new', '面談の会話', true))
  await show()
  expect(sendButton()).toBeDisabled()
  expect(within(sendBar()).getByText('このスペックの担当の会話が終了しているため、送れません。回答は保存されます。'))
    .toBeInTheDocument()
  expect(within(sendBar()).queryByText(/送り先:/)).toBeNull()
  expect(field('Q-01')).toBeEnabled()
  await act(async () => { fireEvent.click(sendButton()) })
  expect(calls(messagesUrl())).toHaveLength(0)
})

it('担当を取れなかったときも送信を押せず、その旨と回答は保存されることを出す', async () => {
  handlers.set(ownerUrl(), () => Response.json({ detail: 'down' }, { status: 500 }))
  await show()
  expect(sendButton()).toBeDisabled()
  expect(within(sendBar()).getByText('送り先の会話を取得できなかったため、送れません。回答は保存されます。'))
    .toBeInTheDocument()
  expect(field('Q-01')).toBeEnabled()
})

it('送れなかったときは「送信しました」を出さず、送れなかったことを出し、もう一度押せる', async () => {
  handlers.set(messagesUrl(), () => Response.json({ detail: 'down' }, { status: 500 }))
  await show()
  await act(async () => { fireEvent.click(sendButton()) })
  expect(calls(messagesUrl())).toHaveLength(1)
  expect(router?.state.location.pathname).toBe('/specs/demo')
  expect(screen.queryByText('会話の画面')).toBeNull()
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送れませんでした')
  expect(within(sendBar()).queryByText(/送信しました/)).toBeNull()
  expect(within(sendBar()).getByText(/^送り先:/)).toHaveTextContent('送り先: 面談の会話')
  expect(sendButton()).toBeEnabled()

  json(messagesUrl(), { session_id: 'writer-new', item_id: 'item-2', after: 11 })
  await act(async () => { fireEvent.click(sendButton()) })
  expect(calls(messagesUrl())).toHaveLength(2)
  expect(router?.state.location.pathname).toBe('/specs/demo')
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送信しました(送り先: 面談の会話)')
  expect(within(sendBar()).queryByText('送れませんでした')).toBeNull()
})

it('スペックが変わったら前のスペックの送り先を出さず、遅れて届いた前の結果も使わない', async () => {
  let release!: () => void
  handlers.set(ownerUrl(), () => new Promise<Response>((resolve) => {
    release = () => resolve(Response.json(owner('writer-new', '面談の会話')))
  }))
  json('/api/plugins/kiro/projects/proj/specs/other/qa', { ...doc, path: '.kiro/specs/other/qa' })
  json(ownerUrl('other'), owner('writer-other', '別の面談'))
  await show()
  expect(sendButton()).toBeDisabled()
  await act(async () => { await router?.navigate('/specs/other') })
  expect(within(sendBar()).getByText(/送り先:/)).toHaveTextContent('送り先: 別の面談')
  await act(async () => { release() })
  expect(within(sendBar()).getByText(/送り先:/)).toHaveTextContent('送り先: 別の面談')
  expect(within(sendBar()).queryByText('面談の会話')).toBeNull()
})

it('作業の判定が届く前でも、回答欄と送信を使える', async () => {
  handlers.set(runningUrl, () => new Promise<Response>(() => {}))
  await show()
  expect(within(sendBar()).getByText(/送り先:/)).toHaveTextContent('送り先: 面談の会話')
  expect(sendButton()).toBeEnabled()
  expect(within(sendBar()).queryByText('作業中かどうかを調べています…')).toBeNull()
  expect(field('Q-01')).toBeEnabled()
  expect(box('Q-01 保存先', 'B')).toBeEnabled()
})

it('エージェントの指定があれば、そのワークツリーの記録を読み、回答もそこへ保存し、担当もその指定で引く', async () => {
  fakeTimers()
  const agentQa = `${qaUrl}?agent=a1`
  json(agentQa, doc)
  json(`${ownerUrl()}?agent=a1`, owner('writer-new', '面談の会話'))
  handlers.set(`${answerUrl('Q-01')}?agent=a1`, () => Response.json({ ...storage, status: '回答済', rev: 'rev-2',
    choices: storage.choices.map(c => ({ ...c, selected: c.id === 'B' })) }))
  await act(async () => {
    router = createMemoryRouter([{ path: '/specs/:spec', element: <InWebChat><SpecQa project="proj" spec="demo" agent="a1" pathOf={() => '/'} /></InWebChat> }],
      { initialEntries: ['/specs/demo'] })
    render(<RouterProvider router={router} />)
  })
  expect(calls(agentQa)).toHaveLength(1)
  expect(calls(qaUrl)).toHaveLength(0)
  expect(calls(`${ownerUrl()}?agent=a1`)).toHaveLength(1)
  await act(async () => { fireEvent.click(box('Q-01 保存先', 'B')) })
  await wait(0)
  expect(calls(`${answerUrl('Q-01')}?agent=a1`)).toHaveLength(1)
  expect(calls(answerUrl('Q-01'))).toHaveLength(0)
})

it('統括の印のある会話には「続き: <スペックの名前>」だけを送る', async () => {
  json(ownerUrl(), owner('writer-new', '統括の会話', false, true))
  await show()
  await act(async () => { fireEvent.click(sendButton()) })
  expect(sendBodies().map((body) => body.message)).toEqual(['続き: demo'])
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送信しました(送り先: 統括の会話)')
})

it('会話の仕組みが無い環境では、送信のボタンは保存だけを行い「記録しました」と出し、送り先を出さない', async () => {
  json(answerUrl('Q-01'), { ...storage, status: '回答済', rev: 'rev-2', answer: '書いた答え' })
  await act(async () => { render(<SpecQa project="proj" spec="demo" pathOf={() => '/'} />) })
  expect(within(sendBar()).queryByText(/送り先|担当の会話/)).toBeNull()
  fireEvent.change(field('Q-01'), { target: { value: '書いた答え' } })
  await act(async () => { fireEvent.click(sendButton()) })
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('記録しました')
  expect(calls(answerUrl('Q-01'))).toHaveLength(1)
  // 会話の口はどれも呼ばない
  expect(fetchMock.mock.calls.filter(([url]) => !url.startsWith(qaUrl))).toEqual([])
})
