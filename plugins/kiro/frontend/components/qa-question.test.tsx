import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { QuestionCard, type Edit, type QuestionCardProps } from './qa-question'
import type { QaChoice, QaQuestion } from '../api'
import { freshEdit } from '../lib/qa-answers'
import { installMedia } from '@/test/browser'

/** 質問のファイル 1 つ。text は「質問」の項目。ほかの文章の項目は、渡さなければ空にする */
const question = (id: string, title: string, status: QaQuestion['status'], text: string, answer = '',
  extra: Partial<QaQuestion> = {}): QaQuestion => ({
  kind: 'question', id, title, status, select: null, background: '', question: text, why: '', choices: [],
  recommendation: '', answer, conclusion: '', history: [], rev: `rev-${id}`, ...extra,
})
const questions = [
  question('Q-01', '保存先', '未回答', '保存先はどこにしますか'),
  question('Q-02', '認証', '回答済', '認証は要りますか', '要らない'),
  question('Q-03', '画面', '回答済(変更)', '画面の幅は', '狭い幅も'),
  question('Q-04', '言語', '確定', '言語は', '日本語'),
  question('Q-05', '旧案', '取り下げ', '旧案について', '古い回答',
    { history: [{ date: '2026-12-01', note: '前提が変わったため取り下げ' }] }),
]

/** 読んだままの (触れていない) 回答欄の状態 */
const fresh = freshEdit
/** 自由入力だけの書きかけ (選択は読んだまま) */
const typed = (item: QaQuestion, text: string, extra: Partial<Edit> = {}): Edit =>
  ({ ...fresh(item), draft: { ...fresh(item).draft, text }, ...extra })

/** 受け渡しの関数と、開閉の既定 (開いていて、保存できていない入力の印は無い) */
function callbacks() {
  return {
    onDraft: vi.fn<QuestionCardProps['onDraft']>(),
    onSave: vi.fn<QuestionCardProps['onSave']>(async () => ({ kind: 'saved', rev: 'rev-new' })),
    onAdopt: vi.fn<QuestionCardProps['onAdopt']>(),
    onSelect: vi.fn<QuestionCardProps['onSelect']>(),
    onToggle: vi.fn<QuestionCardProps['onToggle']>(),
    open: true,
    unsaved: null as QuestionCardProps['unsaved'],
  }
}
/** 質問を並べて描く。edits に無い質問は、読んだままの状態で出す */
function show(items: QaQuestion[], edits: Record<string, Edit> = {}, disabled = false) {
  const given = callbacks()
  const view = render(<>
    {items.map(item => <QuestionCard key={item.id} question={item} edit={edits[item.id] ?? fresh(item)}
      disabled={disabled} {...given} />)}
  </>)
  return { ...view, given }
}
const card = (title: string) => screen.getByRole('article', { name: title })
const field = (id: string) => screen.getByRole('textbox', { name: `${id} の回答` })

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

it('取り下げた質問は回答を求めていないことを示し、回答の場所と回答欄を出さない', async () => {
  show(questions)
  const item = card('Q-05 旧案')
  expect(within(item).getByText('回答を求めていません(取り下げ)')).toBeInTheDocument()
  expect(within(item).getByText(/前提が変わったため取り下げ/)).toBeInTheDocument()
  expect(within(item).queryByRole('textbox')).toBeNull()
  expect(within(item).queryByText('古い回答')).toBeNull()
  expect(within(card('Q-01 保存先')).queryByText('回答を求めていません(取り下げ)')).toBeNull()
})

// --- 構造化した項目の並びと見出し (8.2、8.3) ---

/** すべての文章の項目を埋めた、選択肢のある質問 */
const full = (extra: Partial<QaQuestion> = {}) => question('Q-01', '保存先', '回答済', '保存先はどこにしますか', '', {
  select: 'single',
  background: 'いまは**ブラウザの中**だけに残している',
  why: '答えによって、バックアップの手順が変わる',
  choices: [{ id: 'A', text: 'S3', recommended: false, selected: false },
    { id: 'B', text: 'ローカルのディスク', recommended: true, selected: true }],
  recommendation: 'B。費用がかからない',
  conclusion: 'ローカルのディスクに置く',
  history: [{ date: '2026-11-30', note: '最初は A と答えた' }, { date: '2026-12-02', note: 'B に変えた' }],
  ...extra,
})
/** 欄の名前の見出し (小さく薄い字の h4) */
const label = (name: string) => screen.getByRole('heading', { level: 4, name })
const noLabel = (name: string) => expect(screen.queryByRole('heading', { level: 4, name })).toBeNull()
const follows = (items: HTMLElement[]) => {
  for (let i = 1; i < items.length; i += 1) {
    expect(items[i - 1].compareDocumentPosition(items[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  }
}

it('1 問を 背景 → 質問 → 影響 → 推奨 → 結論 → 経緯 → 選択肢 → 保存の表示 の順に描く (4.1、4.2)', () => {
  show([full()])
  follows([
    label('背景'), screen.getByText('ブラウザの中', { selector: 'strong' }),
    label('質問'), screen.getByText('保存先はどこにしますか'),
    label('影響'), screen.getByText('答えによって、バックアップの手順が変わる'),
    label('推奨'), screen.getByText('B。費用がかからない'),
    label('結論'), screen.getByText('ローカルのディスクに置く'),
    label('経緯'), screen.getByText(/最初は A と答えた/),
    screen.getByRole('group', { name: /^選択肢/ }),
    screen.getByRole('status'),
  ])
  // 選択肢の見出しは選択肢のまとまりの名前だけにし、回答の区画の見出しは回答欄の名前と二重になるので出さない
  noLabel('選択肢')
  noLabel('回答')
  // 前の見出しは出さない (short-labels 3.1、3.2)
  expect(screen.queryByText('なぜ聞くか')).toBeNull()
  expect(screen.queryByText('回答が無い場合')).toBeNull()
})

it('欄の名前は小さく薄い字の見出し、質問は太く一段大きく、推奨は薄い色の枠、選択肢の前に区切りの線 (4.3)', () => {
  show([full()])
  for (const name of ['背景', '質問', '影響', '推奨', '結論', '経緯']) {
    expect(label(name)).toHaveClass('text-xs', 'text-muted-foreground')
  }
  // 質問の文は、太く一段大きい
  const asked = screen.getByText('保存先はどこにしますか').closest('[data-field="question"] .prose')
  expect(asked).toHaveClass('font-semibold', 'text-base!')
  // 推奨は薄い色の枠で囲む。ほかの欄は囲まない
  const recommended = screen.getByText('B。費用がかからない').closest('[data-field="recommendation"]')
  expect(recommended).toHaveClass('rounded-md', 'bg-muted/50')
  expect(screen.getByText('答えによって、バックアップの手順が変わる').closest('[data-field="why"]')).not.toHaveClass('bg-muted/50')
  // 選択肢のまとまりの前に区切りの線
  expect(screen.getByRole('group', { name: /^選択肢/ })).toHaveClass('border-t')
})

it('結論は、あるときだけ描く', () => {
  show([full({ conclusion: '' })])
  noLabel('結論')
  cleanup()
  show([full({ conclusion: '  \n' })])
  noLabel('結論')
  cleanup()
  show([full()])
  expect(label('結論')).toBeInTheDocument()
})

it('経緯は、項目ごとに日付と内容を描き、無ければ見出しごと出さない', () => {
  show([full()])
  const entries = within(card('Q-01 保存先')).getAllByRole('listitem')
    .filter(item => /最初は A と答えた|B に変えた/.test(item.textContent ?? ''))
  expect(entries).toHaveLength(2)
  expect(entries[0]).toHaveTextContent('2026-11-30')
  expect(entries[0]).toHaveTextContent('最初は A と答えた')
  expect(entries[1]).toHaveTextContent('2026-12-02')
  expect(entries[1]).toHaveTextContent('B に変えた')
  cleanup()
  show([full({ history: [] })])
  noLabel('経緯')
})

it('文章の項目は Markdown として描き、機械用の印の行を除く処理は持たない', () => {
  // 構造化した記録には印の行が無いので、文章に書かれたものはそのまま文書の一部として扱う
  show([full({ why: '- 1 つめ\n- 2 つめ' })])
  expect(screen.getByText('1 つめ').tagName).toBe('LI')
})

// --- 状態を持たない部品としての受け渡し ---

it('見出しと状況の印、本文、保存済みの回答を初期値にした回答欄を出す', () => {
  show([questions[1]])
  const item = card('Q-02 認証')
  expect(within(item).getByRole('heading', { name: 'Q-02 認証' })).toBeInTheDocument()
  expect(within(item).getByText('回答済', { selector: '[data-status]' })).toBeInTheDocument()
  expect(within(item).getByText('認証は要りますか')).toBeInTheDocument()
  expect(field('Q-02')).toHaveValue('要らない')
})

it('入力は onDraft に渡し、書きかけは 800ms 止まってから onSave に渡す。止めている間は保存しない', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const target = questions[0]
  const dirty = typed(target, 'S3')
  const view = show([target], { 'Q-01': dirty }, true)
  await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
  expect(view.given.onSave).not.toHaveBeenCalled()
  // 止めるのをやめると、改めて数える
  view.rerender(<QuestionCard question={target} edit={dirty} disabled={false} {...view.given} />)
  fireEvent.change(field('Q-01'), { target: { value: 'S3 にする' } })
  expect(view.given.onDraft).toHaveBeenCalledWith('Q-01', 'S3 にする')
  await act(async () => { await vi.advanceTimersByTimeAsync(799) })
  expect(view.given.onSave).not.toHaveBeenCalled()
  await act(async () => { await vi.advanceTimersByTimeAsync(1) })
  expect(view.given.onSave).toHaveBeenCalledExactlyOnceWith('Q-01', { text: 'S3', selected: null }, 'rev-Q-01')
})

it('保存の状態ごとの表示を出し、失敗では「もう一度保存」で onSave を呼ぶ', () => {
  const target = questions[0]
  const view = show([target], { 'Q-01': typed(target, 'S3', { save: 'saving' }) })
  expect(screen.getByRole('status')).toHaveTextContent('保存しています…')
  view.rerender(<QuestionCard question={target} edit={{ ...typed(target, 'S3', { save: 'saved' }), saved: { text: 'S3', selected: null } }}
    disabled={false} {...view.given} />)
  expect(screen.getByRole('status')).toHaveTextContent('保存しました')
  view.rerender(<QuestionCard question={target} disabled={false} {...view.given}
    edit={typed(target, 'S3', { save: 'failed', error: '書き込めませんでした' })} />)
  expect(screen.getByText('保存できませんでした')).toBeInTheDocument()
  expect(screen.getByText('書き込めませんでした')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'もう一度保存' }))
  expect(view.given.onSave).toHaveBeenCalledExactlyOnceWith('Q-01', { text: 'S3', selected: null }, 'rev-Q-01')
})

it('食い違いでは、ファイルの側の回答を並べ、上書きはファイルの版で onSave、取り込みは onAdopt を呼ぶ', () => {
  const target = questions[1]
  const current = { ...question('Q-02', '認証', '回答済', '認証は要りますか', 'OAuth にする'), rev: 'rev-file' }
  const { given } = show([target], { 'Q-02': typed(target, 'パスワードだけ', { save: 'conflict', current }) })
  expect(field('Q-02')).toHaveValue('パスワードだけ')
  expect(screen.getByRole('status')).toHaveTextContent('ファイルの内容と競合しています')
  const fileSide = screen.getByRole('group', { name: 'どちらを残しますか' })
  expect(within(fileSide).getByText('OAuth にする')).toBeInTheDocument()
  fireEvent.click(within(fileSide).getByRole('button', { name: '自分の入力で上書き' }))
  expect(given.onSave).toHaveBeenCalledExactlyOnceWith('Q-02', { text: 'パスワードだけ', selected: null }, 'rev-file')
  fireEvent.click(within(fileSide).getByRole('button', { name: 'ファイルの内容にする' }))
  expect(given.onAdopt).toHaveBeenCalledExactlyOnceWith('Q-02', current)
})

// --- 選択肢のチェックボックス ---

const choice = (id: string, text: string, recommended = false, selected = false): QaChoice =>
  ({ id, text, recommended, selected })
/** 選択肢のある質問 */
const withChoices = (select: 'single' | 'multi', choices: QaChoice[], extra: Partial<QaQuestion> = {}): QaQuestion =>
  ({ ...question('Q-01', '保存先', '未回答', '保存先はどこにしますか'), select, choices, ...extra })
/** 選択を書きかけにした回答欄の状態。selected が無ければ読んだまま */
const picked = (item: QaQuestion, selected?: string[], extra: Partial<Edit> = {}): Edit =>
  ({ ...fresh(item), ...(selected && { draft: { ...fresh(item).draft, selected } }), ...extra })
const storage = [choice('A', 'S3'), choice('B', 'ローカルのディスク', true), choice('C', 'データベース')]

/** 選択の受け渡しを付けて 1 つの質問を描く */
function showChoices(item: QaQuestion, selected?: string[], disabled = false) {
  const given = callbacks()
  const view = render(<QuestionCard question={item} edit={picked(item, selected)} disabled={disabled} {...given} />)
  return { ...view, given }
}
const group = () => screen.getByRole('group', { name: /^選択肢/ })
const isOther = (item: HTMLElement) => item.closest('[data-testid="qa-other-row"]') !== null
const box = (id: string) => within(group()).getByRole('checkbox', { name: new RegExp(`^${id}\\b`) })

it('選択肢ごとに記号と内容のチェックボックスを出し、推奨の印を文字で示し、見出しに選び方を出す', () => {
  showChoices(withChoices('single', storage))
  expect(group()).toHaveAccessibleName('選択肢(1 つだけ選べます)')
  expect(within(group()).getAllByRole('checkbox').filter(item => !isOther(item))).toHaveLength(3)
  expect(box('A')).toHaveAccessibleName('A S3')
  expect(box('B')).toHaveAccessibleName('B 推奨 ローカルのディスク')
  expect(within(group()).getAllByText('推奨')).toHaveLength(1)
  cleanup()
  showChoices(withChoices('multi', storage))
  expect(group()).toHaveAccessibleName('選択肢(複数選べます)')
})

it('選択肢の行は 1 つの枠にまとめ、印は 1 つだけでは丸、複数可では四角、選択肢の無い質問では丸にする', () => {
  // 「その他」の行の印は、別のテスト (qa-other-row.test.tsx) で確かめる
  const marks = () => within(group()).getAllByRole('checkbox').filter(item => !isOther(item)).map(item => item.dataset.mark)
  showChoices(withChoices('single', storage))
  expect(marks()).toEqual(['round', 'round', 'round'])
  // 行ごとの枠をやめ、行を囲む 1 つの枠と行の間の線にする
  const rows = within(group()).getAllByRole('checkbox').filter(item => !isOther(item)).map(item => item.closest('label'))
  const list = rows[0]?.parentElement
  expect(rows.every(row => row?.parentElement === list)).toBe(true)
  expect(list).toHaveClass('border', 'divide-y')
  for (const row of rows) expect(row).not.toHaveClass('border')
  cleanup()
  showChoices(withChoices('multi', storage))
  expect(marks()).toEqual(['square', 'square', 'square'])
  cleanup()
  showChoices({ ...question('Q-02', '方針', '未回答', 'ほかに気になることは'), choices: [choice('推奨どおり', '', true)] })
  expect(marks()).toEqual(['round'])
})

it('選んだ行は、印のチェックで見分けられる (丸の印もチェックボックスのまま、もう一度押すと外せる)', async () => {
  const user = userEvent.setup()
  const { given } = showChoices(withChoices('single', storage), ['B'])
  expect(box('B')).toBeChecked()
  expect(box('B')).toHaveAttribute('type', 'checkbox')
  expect(box('A')).not.toBeChecked()
  await user.click(box('B'))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', [])
})

it('選択は、触れていなければファイルの選択を、選び直していればその書きかけを、チェックの状態にする', () => {
  const item = withChoices('multi', [choice('A', 'S3', false, true), choice('B', 'ディスク'), choice('C', 'DB', false, true)])
  const view = showChoices(item)
  expect(box('A')).toBeChecked()
  expect(box('B')).not.toBeChecked()
  expect(box('C')).toBeChecked()
  view.rerender(<QuestionCard question={item} edit={picked(item, ['B'])} disabled={false} {...view.given} />)
  expect(box('A')).not.toBeChecked()
  expect(box('B')).toBeChecked()
  expect(box('C')).not.toBeChecked()
})

it('文字の部分を押すと切り替わる。1 つだけは置き換え、選んでいるものは外す', async () => {
  const user = userEvent.setup()
  const { given } = showChoices(withChoices('single', storage), ['A'])
  await user.click(within(group()).getByText('ローカルのディスク'))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['B'])
  await user.click(within(group()).getByText('S3'))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', [])
})

it('複数可は、足すと選択肢の順に並べ、選んでいるものを押すと外す', async () => {
  const user = userEvent.setup()
  const order = [choice('A', 'S3'), choice('C', 'データベース'), choice('B', 'ディスク')]
  const { given } = showChoices(withChoices('multi', order), ['A', 'B'])
  await user.click(within(group()).getByText('データベース'))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['A', 'C', 'B'])
  await user.click(within(group()).getByText('S3'))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['B'])
})

it('キーボードでも切り替えられる (Tab で移り、Space で切り替える)', async () => {
  const user = userEvent.setup()
  const { given } = showChoices(withChoices('multi', storage))
  // 最初は見出しの開閉のボタンに移り、その次から選択肢に移る
  await user.tab()
  expect(screen.getByRole('button', { name: 'Q-01 保存先' })).toHaveFocus()
  await user.tab()
  expect(box('A')).toHaveFocus()
  await user.keyboard(' ')
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['A'])
  await user.tab()
  expect(box('B')).toHaveFocus()
  await user.keyboard(' ')
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['B'])
})

it('止めている間は、チェックボックスも押せない', async () => {
  const user = userEvent.setup()
  const { given } = showChoices(withChoices('single', storage), [], true)
  for (const id of ['A', 'B', 'C']) expect(box(id)).toBeDisabled()
  await user.click(within(group()).getByText('S3'))
  expect(given.onSelect).not.toHaveBeenCalled()
})

it('選択肢の無い質問の「推奨どおり」は、選び方を書かずに 1 つだけ出し、自由入力は「その他」の行に出す', async () => {
  const user = userEvent.setup()
  const open = { ...question('Q-02', '方針', '未回答', 'ほかに気になることは'), choices: [choice('推奨どおり', '', true)] }
  const { given } = showChoices(open)
  expect(group()).toHaveAccessibleName('選択肢')
  expect(within(group()).getAllByRole('checkbox').filter(item => !isOther(item))).toHaveLength(1)
  expect(screen.queryByText(/選べます/)).toBeNull()
  // 「推奨どおり」はそれ自体が推奨なので、推奨の印を重ねない
  expect(within(group()).queryByText('推奨')).toBeNull()
  await user.click(within(group()).getByText('推奨どおり'))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-02', ['推奨どおり'])
  expect(within(group()).getByTestId('qa-other-row')).toContainElement(field('Q-02'))
})

it('並びは 質問 → 推奨 → 選択肢の行と「その他」の行 → 保存の表示 にし、自由入力は選択肢の枠の中だけに出す', () => {
  showChoices(withChoices('single', storage, { recommendation: 'ディスクなら費用がかからない' }))
  const order = [screen.getByText('保存先はどこにしますか'), screen.getByText('ディスクなら費用がかからない'), group(), screen.getByRole('status')]
  for (let i = 1; i < order.length; i += 1) {
    expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  }
  // 自由入力は「その他」の行の中だけにあり、その行は選択肢の行と同じ枠の最後に置く
  expect(screen.getAllByRole('textbox')).toHaveLength(1)
  const other = within(group()).getByTestId('qa-other-row')
  expect(other).toContainElement(field('Q-01'))
  expect(other.parentElement).toHaveClass('border', 'divide-y')
  expect(other.parentElement?.lastElementChild).toBe(other)
  // 回答の区画の見出しは出さない
  noLabel('回答')
})

it('「選択肢」の見出しは選択肢のまとまりの名前だけにし、二重にしない。文章の中の太字には触れない', () => {
  showChoices(withChoices('single', storage))
  noLabel('選択肢')
  expect(screen.getAllByText(/^選択肢/)).toHaveLength(1)
  cleanup()
  showChoices(withChoices('single', storage, { question: '**選択肢**\n\nの中から選んでください' }))
  expect(screen.getByText('選択肢', { selector: 'strong' })).toBeInTheDocument()
})

it('選択肢が 1 つも無い質問では、チェックボックスを出さず自由入力だけを出す', () => {
  // 新しい記録では選択肢の無い質問も「推奨どおり」を 1 つ持つが、空で届いても答えられるようにしておく
  showChoices(question('Q-01', '保存先', '回答済', '保存先は', 'S3 にする'))
  expect(screen.queryByTestId('qa-other-row')).toBeNull()
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(screen.queryByRole('group', { name: /^選択肢/ })).toBeNull()
  expect(field('Q-01')).toHaveValue('S3 にする')
})

it('取り下げた質問には、選択肢があってもチェックボックスも自由入力も出さない', () => {
  showChoices(withChoices('single', storage, { status: '取り下げ' }))
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(screen.queryByTestId('qa-other-row')).toBeNull()
  expect(screen.getByText('回答を求めていません(取り下げ)')).toBeInTheDocument()
})

// --- 選択の保存と食い違い ---

it('選択が保存済みと違えば、入力の止まりを待たずにすぐ onSave に選択と自由入力の組を渡す', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const item = withChoices('single', storage)
  const { given } = showChoices(item, ['B'])
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  expect(given.onSave).toHaveBeenCalledExactlyOnceWith('Q-01', { text: '', selected: ['B'] }, 'rev-Q-01')
})

it('自由入力だけが違えば、今までどおり 800ms 待ってから保存する (選択も組にして渡す)', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const item = withChoices('multi', [choice('A', 'S3', false, true), choice('B', 'ディスク')])
  const given = callbacks()
  render(<QuestionCard question={item} edit={picked(item, undefined, { draft: { text: '理由も', selected: ['A'] } })}
    disabled={false} {...given} />)
  await act(async () => { await vi.advanceTimersByTimeAsync(799) })
  expect(given.onSave).not.toHaveBeenCalled()
  await act(async () => { await vi.advanceTimersByTimeAsync(1) })
  expect(given.onSave).toHaveBeenCalledExactlyOnceWith('Q-01', { text: '理由も', selected: ['A'] }, 'rev-Q-01')
})

it('食い違いでは、ファイルの側の選択と自由入力を並べる', () => {
  const item = withChoices('multi', storage, { status: '回答済' })
  const current = { ...withChoices('multi', [choice('A', 'S3', false, true), choice('B', 'ディスク', true), choice('C', 'DB', false, true)]),
    answer: '両方使う', rev: 'rev-file' }
  render(<QuestionCard question={item} edit={picked(item, ['B'], { save: 'conflict', current })} disabled={false} {...callbacks()} />)
  const fileSide = screen.getByRole('group', { name: 'どちらを残しますか' })
  expect(within(fileSide).getByText('選択: A, C')).toBeInTheDocument()
  expect(within(fileSide).getByText('両方使う')).toBeInTheDocument()
  // こちらの書きかけの選択は、チェックボックスに残る
  expect(box('B')).toBeChecked()
  expect(box('A')).not.toBeChecked()
})

it('食い違いで、ファイルの側に選択が無ければ、選択が無いことを示す', () => {
  const item = withChoices('single', storage, { status: '回答済' })
  const current = { ...item, answer: 'メモだけ', rev: 'rev-file' }
  render(<QuestionCard question={item} edit={picked(item, ['A'], { save: 'conflict', current })} disabled={false} {...callbacks()} />)
  const fileSide = screen.getByRole('group', { name: 'どちらを残しますか' })
  expect(within(fileSide).getByText('選択: なし')).toBeInTheDocument()
  expect(within(fileSide).getByText('メモだけ')).toBeInTheDocument()
})

it('選択肢の内容の中のリンクを押しても、チェックは切り替わらない', () => {
  // label の中のリンク (対話できる要素) を押したときは、label はチェックボックスを切り替えない (HTML の仕様。jsdom も同じ)。
  // user-event の click は label の働きを自前で真似て、この例外を扱わないので、ここでは素の click を送る
  const { given } = showChoices(withChoices('single', [choice('A', '[仕様](https://example.com/spec) に従う'), choice('B', 'ほか')]))
  fireEvent.click(within(group()).getByRole('link', { name: '仕様' }))
  expect(given.onSelect).not.toHaveBeenCalled()
  fireEvent.click(within(group()).getByText(/に従う/))
  expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['A'])
})

// --- 「その他」の行 ---

/** 幅の判定 (matchMedia) を差し替える。wide なら広い幅 */
function stubWidth(wide: boolean) {
  installMedia(() => wide)
}

/** 回答欄の状態を持つ小さな使う側。onDraft と onSelect で受けた値を書きかけに戻す */
function live(item: QaQuestion, edit: Edit = fresh(item)) {
  const given = callbacks()
  function Harness() {
    const [state, setState] = useState(edit)
    return <QuestionCard question={item} edit={state} disabled={false} {...given}
      onDraft={(id, text) => {
        given.onDraft(id, text)
        setState(previous => ({ ...previous, draft: { ...previous.draft, text } }))
      }}
      onSelect={(id, selected) => {
        given.onSelect(id, selected)
        setState(previous => ({ ...previous, draft: { ...previous.draft, selected } }))
      }} />
  }
  render(<Harness />)
  return given
}
const other = () => within(group()).getByRole('checkbox', { name: 'その他' })
const otherState = () => within(group()).getByTestId('qa-other-row').dataset.state
/** 保存済みの回答 (選択と自由入力) を持つ版 2 の質問 */
const answered = (select: 'single' | 'multi', selected: string[], answer: string, extra: Partial<QaQuestion> = {}) =>
  withChoices(select, storage.map(item => ({ ...item, selected: selected.includes(item.id) })), { status: '回答済', answer, ...extra })

describe('「その他」の行と、ほかの選択の外し方', () => {
  it('1 つだけ: どの幅でも「その他」に書き始めると、ほかの選択を外し、印を押すと入力欄にフォーカスするだけ (5.1)', async () => {
    for (const wide of [true, false]) {
      stubWidth(wide)
      const user = userEvent.setup()
      const given = live(answered('single', ['B'], ''))
      expect(box('B')).toBeChecked()
      expect(field('Q-01')).toBeVisible()
      // 印を押しても、選択も文章も変えず、入力欄にフォーカスする
      await user.click(other())
      expect(field('Q-01')).toHaveFocus()
      expect(box('B')).toBeChecked()
      expect(given.onSelect).not.toHaveBeenCalled()
      expect(given.onDraft).not.toHaveBeenCalled()
      await user.keyboard('C')
      expect(given.onSelect).toHaveBeenCalledExactlyOnceWith('Q-01', [])
      expect(given.onDraft).toHaveBeenLastCalledWith('Q-01', 'C')
      expect(box('B')).not.toBeChecked()
      expect(other()).toBeChecked()
      cleanup()
    }
  })

  it('1 つだけ: 「その他」に書いてある間にほかの選択肢を選ぶと、「その他」を外して自由入力を空にする', async () => {
    const user = userEvent.setup()
    const given = live(answered('single', [], 'メモ'))
    expect(otherState()).toBe('on')
    await user.click(box('A'))
    expect(given.onSelect).toHaveBeenLastCalledWith('Q-01', ['A'])
    expect(given.onDraft).toHaveBeenLastCalledWith('Q-01', '')
    expect(field('Q-01')).toHaveValue('')
    expect(otherState()).toBe('off')
  })

  it('1 つだけ: スマホ相当の幅で「その他」に書き始めると、ほかの選択を外す', async () => {
    const user = userEvent.setup()
    const given = live(answered('single', ['B'], ''))
    await user.type(field('Q-01'), 'C')
    expect(given.onSelect).toHaveBeenCalledExactlyOnceWith('Q-01', [])
    expect(box('B')).not.toBeChecked()
  })

  it('選択肢の無い質問は「推奨どおり」と「その他」の 2 行を出し、1 つだけと同じように互いに外す', async () => {
    const user = userEvent.setup()
    const open = { ...question('Q-02', '方針', '未回答', 'ほかに気になることは'), choices: [choice('推奨どおり', '', true)] }
    const given = live(open)
    expect(within(group()).getByText('推奨どおり')).toBeInTheDocument()
    expect(within(group()).getByTestId('qa-other-row')).toContainElement(field('Q-02'))
    await user.click(within(group()).getByText('推奨どおり'))
    expect(given.onSelect).toHaveBeenLastCalledWith('Q-02', ['推奨どおり'])
    await user.type(field('Q-02'), 'X')
    expect(given.onSelect).toHaveBeenLastCalledWith('Q-02', [])
    // 「推奨どおり」は日本語なので、box() の \b では探せない
    const recommended = within(group()).getByRole('checkbox', { name: /^推奨どおり/ })
    expect(recommended).not.toBeChecked()
    await user.click(recommended)
    expect(field('Q-02')).toHaveValue('')
    expect(given.onDraft).toHaveBeenLastCalledWith('Q-02', '')
  })

  it('複数可: 「その他」と選択肢は互いに外さない', async () => {
    stubWidth(true)
    const user = userEvent.setup()
    const given = live(answered('multi', ['A'], ''))
    await user.type(field('Q-01'), 'X')
    // 書いても、選択肢の表示を外さない
    expect(box('A')).toBeChecked()
    await user.click(box('B'))
    expect(given.onSelect).toHaveBeenCalledExactlyOnceWith('Q-01', ['A', 'B'])
    expect(field('Q-01')).toHaveValue('X')
    expect(other()).toBeChecked()
    expect(box('A')).toBeChecked()
  })

  it('1 つだけで選択と自由入力の両方がある回答は、読み込んだだけでは何も外さない', async () => {
    for (const wide of [true, false]) {
      stubWidth(wide)
      const given = live(answered('single', ['B'], 'B に加えて'))
      expect(box('B')).toBeChecked()
      expect(otherState()).toBe('on')
      expect(field('Q-01')).toHaveValue('B に加えて')
      // 書き足しても (空からではないので) 選択は外さない
      await userEvent.setup().type(field('Q-01'), '!')
      expect(given.onSelect).not.toHaveBeenCalled()
      expect(box('B')).toBeChecked()
      cleanup()
    }
  })

  it('「その他」の欄を離れると、待たずに保存する (版 1 の自由入力と同じ判定)', () => {
    const item = withChoices('single', storage)
    const given = callbacks()
    render(<QuestionCard question={item} edit={typed(item, 'メモ')} disabled={false} {...given} />)
    fireEvent.blur(field('Q-01'))
    expect(given.onSave).toHaveBeenCalledExactlyOnceWith('Q-01', { text: 'メモ', selected: [] }, 'rev-Q-01')
  })

  it('食い違いの説明は、版 2 では「その他」に合わせ、版 1 では今のまま', () => {
    const item = withChoices('single', storage, { status: '回答済' })
    const current = { ...item, answer: 'メモだけ', rev: 'rev-file' }
    render(<QuestionCard question={item} edit={picked(item, ['A'], { save: 'conflict', current })} disabled={false} {...callbacks()} />)
    expect(screen.getByText('上の選択と「その他」があなたの入力、下がいまのファイルの選択と回答です。')).toBeInTheDocument()
    cleanup()
    const v1 = questions[1]
    render(<QuestionCard question={v1} disabled={false} {...callbacks()}
      edit={typed(v1, '別の案', { save: 'conflict', current: { ...v1, answer: 'OAuth', rev: 'rev-file' } })} />)
    expect(screen.getByText('上の回答欄があなたの入力、下がいまのファイルの回答です。')).toBeInTheDocument()
  })
})

// --- 見出しでの開け閉め (3.3〜3.6、3.11、6.1、6.3、6.6、6.8、9.3〜9.6) ---

describe('見出しでの開け閉め', () => {
  const toggle = (title: string) => screen.getByRole('button', { name: title })
  /** 見出しのボタンが指す本体の枠 */
  const body = (title: string) => {
    const controls = toggle(title).getAttribute('aria-controls')
    expect(controls).toBeTruthy()
    const element = document.getElementById(controls!)
    expect(element).not.toBeNull()
    return element!
  }
  /** 隠した本体の外にある、その文字の要素 (本体の「結論」の節にも同じ文字がある) */
  const shown = (text: string) => screen.queryAllByText(text).filter(element => !element.closest('[hidden]'))
  /** 閉じた質問を 1 つ描く */
  function closed(item: QaQuestion, edit: Edit = fresh(item), extra: Partial<QuestionCardProps> = {}) {
    const given = callbacks()
    const view = render(<QuestionCard question={item} edit={edit} disabled={false} {...given} open={false} {...extra} />)
    return { ...view, given }
  }
  const settled = (conclusion: string) => question('Q-04', '言語', '確定', '言語は', '日本語', { conclusion })

  it('見出しは、開閉の状態を読み上げに伝えるボタンで、見出しの名前と本体の枠を指す', () => {
    const item = settled('日本語にする')
    const view = closed(item)
    const button = toggle('Q-04 言語')
    expect(within(card('Q-04 言語')).getByRole('heading', { name: 'Q-04 言語' })).toContainElement(button)
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(card('Q-04 言語')).toContainElement(body('Q-04 言語'))
    expect(button.className).toContain('min-h-11')
    view.rerender(<QuestionCard question={item} edit={fresh(item)} disabled={false} {...view.given} open />)
    expect(toggle('Q-04 言語')).toHaveAttribute('aria-expanded', 'true')
  })

  it('閉じると本体を隠し (外さず)、見出しの下に結論の一文と保存できていない入力の印を出す。開くとどちらも出さない', () => {
    const item = settled('  日本語にする\n')
    const view = closed(item, typed(item, '英語も', { save: 'failed' }), { unsaved: 'failed' })
    const article = card('Q-04 言語')
    expect(body('Q-04 言語')).not.toBeVisible()
    expect(body('Q-04 言語')).toHaveAttribute('hidden')
    expect(within(article).getByText('言語は')).not.toBeVisible()
    expect(within(article).queryByRole('textbox')).toBeNull()
    // 前後の空白を除いた結論の一文を、見出しの下 (本体の外) に出す
    const [line] = shown('日本語にする')
    expect(line).toBeVisible()
    expect(body('Q-04 言語')).not.toContainElement(line)
    expect(within(article).getByText('保存できませんでした', { selector: '[data-unsaved]' })).toBeVisible()
    view.rerender(<QuestionCard question={item} edit={typed(item, '英語も', { save: 'failed' })} disabled={false}
      {...view.given} open unsaved="failed" />)
    expect(body('Q-04 言語')).toBeVisible()
    expect(shown('日本語にする').filter(element => !body('Q-04 言語').contains(element))).toHaveLength(0)
    expect(within(card('Q-04 言語')).queryByText('保存できませんでした', { selector: '[data-unsaved]' })).toBeNull()
  })

  it('閉じた見出しの結論の一文は一覧と同じ決まり: 決着して空なら「結論の一文がありません」、決着していなければ出さない', () => {
    closed(settled(' \n'))
    expect(screen.getByText('結論の一文がありません')).toBeVisible()
    cleanup()
    closed(question('Q-01', '保存先', '未回答', '保存先はどこにしますか', '', { conclusion: '書きかけの結論' }))
    expect(screen.queryByText('結論の一文がありません')).toBeNull()
    expect(shown('書きかけの結論')).toHaveLength(0)
  })

  it('見出しを押すと、開いていても閉じていても onToggle に番号を渡す。作業中でも押せる', async () => {
    const user = userEvent.setup()
    const item = settled('日本語にする')
    const { given } = closed(item, fresh(item), { disabled: true })
    expect(toggle('Q-04 言語')).toBeEnabled()
    await user.click(toggle('Q-04 言語'))
    expect(given.onToggle).toHaveBeenCalledExactlyOnceWith('Q-04')
    cleanup()
    const view = show([questions[0]], {}, true)
    await user.click(toggle('Q-01 保存先'))
    expect(view.given.onToggle).toHaveBeenCalledExactlyOnceWith('Q-01')
  })

  it('件名や結論の一文の区切りの無い長い語を折り返す', () => {
    const long = 'あ'.repeat(200)
    closed(question('Q-04', long, '確定', '言語は', '', { conclusion: `${long}。` }))
    expect(screen.getByRole('heading').className).toContain('[overflow-wrap:anywhere]')
    const [line] = shown(`${long}。`)
    expect(line.className).toContain('[overflow-wrap:anywhere]')
  })

  it('質問の枠の上端に、移ってきたときの位置合わせの余白を持つ。見出しのボタンを参照の受け口に渡す', () => {
    const ref = { current: null as HTMLButtonElement | null }
    closed(settled('日本語にする'), undefined, { headingRef: ref })
    expect(card('Q-04 言語').className).toMatch(/scroll-mt-/)
    expect(ref.current).toBe(toggle('Q-04 言語'))
  })

  it('閉じていても、書きかけは 800ms 止まってから onSave に渡す', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    const target = questions[0]
    const { given } = closed(target, typed(target, 'S3'), { unsaved: 'waiting' })
    await act(async () => { await vi.advanceTimersByTimeAsync(799) })
    expect(given.onSave).not.toHaveBeenCalled()
    await act(async () => { await vi.advanceTimersByTimeAsync(1) })
    expect(given.onSave).toHaveBeenCalledExactlyOnceWith('Q-01', { text: 'S3', selected: null }, 'rev-Q-01')
  })

  it('閉じて開くと、入力と保存の失敗の知らせ、食い違いの選択がそのまま出る', () => {
    const target = questions[1]
    const failed = typed(target, 'パスワードだけ', { save: 'failed', error: '書き込めませんでした' })
    const view = show([target], { 'Q-02': failed })
    view.rerender(<QuestionCard question={target} edit={failed} disabled={false} {...view.given} open={false} />)
    view.rerender(<QuestionCard question={target} edit={failed} disabled={false} {...view.given} open />)
    expect(field('Q-02')).toHaveValue('パスワードだけ')
    expect(screen.getByText('書き込めませんでした')).toBeVisible()
    const current = { ...target, answer: 'OAuth にする', rev: 'rev-file' }
    const conflict = typed(target, 'パスワードだけ', { save: 'conflict', current })
    view.rerender(<QuestionCard question={target} edit={conflict} disabled={false} {...view.given} open={false} />)
    view.rerender(<QuestionCard question={target} edit={conflict} disabled={false} {...view.given} open />)
    expect(field('Q-02')).toHaveValue('パスワードだけ')
    expect(within(screen.getByRole('group', { name: 'どちらを残しますか' })).getByText('OAuth にする')).toBeVisible()
  })
})
