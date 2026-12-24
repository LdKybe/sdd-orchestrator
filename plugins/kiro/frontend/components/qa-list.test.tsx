import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { QaList } from './qa-list'
import type { QaBroken, QaEntry, QaQuestion } from '../api'
import { qaCounts } from '../lib/qa'
import type { UnsavedKind } from '../lib/qa-answers'

afterEach(cleanup)

const question = (id: string, title: string, status: QaQuestion['status'], conclusion = ''): QaQuestion => ({
  kind: 'question', id, title, status, select: null, background: '', question: `${title}は`, why: '', choices: [],
  recommendation: '', answer: '', conclusion, history: [], rev: `rev-${id}`,
})
const broken = (id: string): QaBroken => ({ kind: 'broken', id, file: `${id}.yaml`, problems: [], text: '' })

const entries: QaEntry[] = [
  question('Q-01', '保存先', '未回答', '書きかけの結論'),
  question('Q-02', '認証', '回答済'),
  question('Q-03', '画面', '回答済(変更)'),
  question('Q-04', '言語', '確定', '  日本語にする  '),
  question('Q-05', '旧案', '取り下げ', ''),
  broken('Q-06'),
]

function renderList(list: readonly QaEntry[] = entries, unsaved: ReadonlyMap<string, UnsavedKind> = new Map()) {
  const onJump = vi.fn<(id: string) => void>()
  const view = render(<QaList entries={list} counts={qaCounts(list)} unsaved={unsaved} onJump={onJump} />)
  return { ...view, onJump }
}

const rows = () => within(screen.getByRole('navigation', { name: '質問の一覧' })).getAllByRole('button')

describe('QaList', () => {
  it('すべての質問を番号順に 1 問 1 行で並べ、行の名前に番号と件名を含める', () => {
    renderList()
    const list = screen.getByRole('list')
    expect(within(list).getAllByRole('listitem')).toHaveLength(6)
    const names = rows().map(row => row.textContent ?? '')
    expect(names).toHaveLength(6)
    ;['Q-01', 'Q-02', 'Q-03', 'Q-04', 'Q-05', 'Q-06'].forEach((id, index) => expect(names[index]).toContain(id))
    expect(screen.getByRole('button', { name: /Q-01.*保存先/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Q-04.*言語/ })).toBeInTheDocument()
  })

  it('読める質問の行に状況の印を出す', () => {
    renderList()
    const [q1, q2, q3, q4, q5] = rows()
    expect(within(q1).getByText('未回答')).toHaveAttribute('data-status', 'unanswered')
    expect(within(q2).getByText('回答済')).toHaveAttribute('data-status', 'answered')
    expect(within(q3).getByText('回答済(変更)')).toHaveAttribute('data-status', 'changed')
    expect(within(q4).getByText('確定')).toHaveAttribute('data-status', 'confirmed')
    expect(within(q5).getByText('取り下げ')).toHaveAttribute('data-status', 'withdrawn')
  })

  it('結論の一文は決着した質問だけに、前後の空白を除いて出す', () => {
    renderList()
    const [q1, q2, q3, q4] = rows()
    expect(within(q4).getByText('日本語にする')).toBeInTheDocument()
    // 決着していない質問には、conclusion が書かれていても出さない
    expect(within(q1).queryByText('書きかけの結論')).toBeNull()
    for (const row of [q1, q2, q3]) expect(within(row).queryByText('結論の一文がありません')).toBeNull()
  })

  it('決着したのに結論が書かれていなければ「結論の一文がありません」を出す', () => {
    renderList()
    expect(within(rows()[4]).getByText('結論の一文がありません')).toBeInTheDocument()
    expect(within(rows()[3]).queryByText('結論の一文がありません')).toBeNull()
  })

  it('長い結論も省略せず、区切りの無い語も折り返せる組み方にする', () => {
    const long = 'あ'.repeat(300)
    const word = 'x'.repeat(200)
    renderList([question('Q-01', word, '確定', long)])
    const conclusion = screen.getByText(long)
    expect(conclusion.textContent).toBe(long)
    expect(conclusion.className).toMatch(/overflow-wrap:anywhere|break-/)
    expect(screen.getByText(word).className).toMatch(/overflow-wrap:anywhere|break-/)
  })

  it('読めない質問の行には番号と「読み込めません」の印を出す', () => {
    renderList()
    const row = rows()[5]
    expect(row).toHaveTextContent('Q-06')
    expect(within(row).getByText('読み込めません')).toBeInTheDocument()
    expect(within(row).queryByText('結論の一文がありません')).toBeNull()
  })

  it('保存できていない入力のある質問にだけ、その種類の印を出す', () => {
    renderList(entries, new Map<string, UnsavedKind>([['Q-01', 'waiting'], ['Q-02', 'failed'], ['Q-04', 'conflict']]))
    const [q1, q2, q3, q4, q5] = rows()
    expect(within(q1).getByText('保存待ち')).toHaveAttribute('data-unsaved', 'waiting')
    expect(within(q2).getByText('保存できませんでした')).toHaveAttribute('data-unsaved', 'failed')
    expect(within(q4).getByText('競合')).toHaveAttribute('data-unsaved', 'conflict')
    for (const row of [q3, q5]) expect(row.querySelector('[data-unsaved]')).toBeNull()
  })

  it('一覧の上に数の行を出す', () => {
    renderList()
    const nav = screen.getByRole('navigation', { name: '質問の一覧' })
    // 回答済には変更した回答も数える。読めない質問はどれにも数えない
    expect(nav).toHaveTextContent('未回答 1・回答済 2・確定 1・取り下げ 1')
  })

  it('行を押すと、その質問の番号で移る合図を出す', async () => {
    const user = userEvent.setup()
    const { onJump } = renderList()
    await user.click(rows()[3])
    expect(onJump).toHaveBeenLastCalledWith('Q-04')
    await user.click(rows()[5])
    expect(onJump).toHaveBeenLastCalledWith('Q-06')
    expect(onJump).toHaveBeenCalledTimes(2)
  })

  it('行はキーボードで選んで押せる', async () => {
    const user = userEvent.setup()
    const { onJump } = renderList()
    await user.tab()
    expect(rows()[0]).toHaveFocus()
    await user.tab()
    expect(rows()[1]).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(onJump).toHaveBeenLastCalledWith('Q-02')
    await user.tab()
    await user.keyboard(' ')
    expect(onJump).toHaveBeenLastCalledWith('Q-03')
  })

  it('行は押せない状態にせず、幅いっぱいで高さは最低 44px にする', () => {
    renderList()
    for (const row of rows()) {
      expect(row).toBeEnabled()
      expect(row).toHaveAttribute('type', 'button')
      expect(row.className).toContain('w-full')
      expect(row.className).toContain('min-h-11')
    }
  })

  it('質問が 1 つも無ければ何も出さない', () => {
    const { container } = renderList([])
    expect(container).toBeEmptyDOMElement()
  })
})
