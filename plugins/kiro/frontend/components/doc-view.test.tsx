import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it } from 'vitest'

import { DocView } from './doc-view'

const documents = [
  { name: 'requirements.md', to: '/specs/p/demo/requirements.md' },
  { name: 'design.md', to: '/specs/p/demo/design.md' },
  { name: 'tasks.md', to: '/specs/p/demo/tasks.md' },
]
const view = (text: string, current = 'design.md') =>
  render(<MemoryRouter><DocView documents={documents} current={current} text={text} /></MemoryRouter>)
const switcher = () => screen.getByRole('navigation', { name: 'ドキュメント' })

afterEach(cleanup)

it('切り替えのリンクを渡した順に出し、それぞれのアドレスに向ける', () => {
  view('# 本文')
  const links = within(switcher()).getAllByRole('link')
  expect(links.map((a) => a.textContent)).toEqual(['requirements.md', 'design.md', 'tasks.md'])
  expect(links.map((a) => a.getAttribute('href'))).toEqual(documents.map((d) => d.to))
})

it('いまの書類にだけ aria-current="page" を付ける', () => {
  view('# 本文', 'tasks.md')
  expect(within(switcher()).getByRole('link', { name: 'tasks.md' })).toHaveAttribute('aria-current', 'page')
  expect(within(switcher()).getByRole('link', { name: 'design.md' })).not.toHaveAttribute('aria-current')
  expect(within(switcher()).getByRole('link', { name: 'requirements.md' })).not.toHaveAttribute('aria-current')
})

it('切り替えの列だけを横にスクロールさせる', () => {
  view('# 本文')
  expect(within(switcher()).getByRole('list')).toHaveClass('overflow-x-auto')
})

it('本文の Markdown を見出し・箇条書き・表・コードとして描く', () => {
  view('# 設計\n\n- 一つ目\n- 二つ目\n\n| 名前 | 値 |\n|---|---|\n| a | 1 |\n\n```ts\nconst x = 1\n```\n')
  expect(screen.getByRole('heading', { name: '設計' })).toBeInTheDocument()
  expect(screen.getByText('一つ目').closest('li')).toBeInTheDocument()
  expect(screen.getByRole('cell', { name: '1' })).toBeInTheDocument()
  expect(screen.getByRole('table').parentElement).toHaveClass('overflow-x-auto')
  expect(screen.getByText('const x = 1').closest('pre')).toBeInTheDocument()
})

it('チェックボックスは完了と未完了を見分けられ、切り替えられない', () => {
  view('- [x] 済んだタスク\n- [ ] 残りのタスク\n')
  const boxes = screen.getAllByRole('checkbox')
  expect(boxes).toHaveLength(2)
  expect(boxes[0]).toBeChecked()
  expect(boxes[1]).not.toBeChecked()
  for (const box of boxes) expect(box).toBeDisabled()
})

it('描けない Mermaid の図は、もとの文字列のまま出し、ほかの部分も描く', () => {
  view('# 前\n\n```mermaid\nflowchart TD\n  A --> B\n```\n\n後ろの段落\n')
  expect(screen.getByText(/flowchart TD/).closest('pre')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: '前' })).toBeInTheDocument()
  expect(screen.getByText('後ろの段落')).toBeInTheDocument()
})

it('本文の枠は、長い語や URL で幅を広げない', () => {
  view('https://example.com/' + 'a'.repeat(300))
  const body = screen.getByRole('article')
  expect(body).toHaveClass('min-w-0', 'break-words', '[&_:is(th,td)]:min-w-[7em]')
  // anywhere にすると表のセルまで縮み、表が横スクロールせずに識別子を細かく折り返してしまう
  expect(body.className).not.toMatch(/overflow-wrap:\s*anywhere/)
})

it('中身を渡したときは、本文の代わりにそれを置き、切り替えの列はそのまま出す', () => {
  render(<MemoryRouter>
    <DocView documents={documents} current="tasks.md"><p>別の中身</p></DocView>
  </MemoryRouter>)
  expect(screen.getByText('別の中身')).toBeInTheDocument()
  expect(screen.queryByRole('article')).toBeNull()
  expect(within(switcher()).getAllByRole('link')).toHaveLength(3)
  expect(within(switcher()).getByRole('link', { name: 'tasks.md' })).toHaveAttribute('aria-current', 'page')
})
