import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'

import { SpecProgress } from './spec-progress'
import type { SpecSummary } from '../api'
import { formatUpdated } from '@/lib/format'

const updatedAt = 1_700_000_000
const spec = (overrides: Partial<SpecSummary> = {}): SpecSummary => ({
  name: 'web-spec-viewer',
  phase: 'design-generated',
  approvals: { requirements: true, design: false, tasks: false },
  tasks: { state: 'counted', done: 12, total: 26 },
  updated_at: updatedAt,
  waits: { approval: false, questions: [] },
  archived_at: null,
  change_size: null,
  work: null,
  ...overrides,
})
const item = (label: string) => screen.getByText(label, { selector: '[data-label]' }).closest('li')!

afterEach(cleanup)

it('段階・承認・タスク・更新日時を出す', () => {
  render(<SpecProgress spec={spec()} />)
  expect(item('段階')).toHaveTextContent('段階 設計')
  expect(item('承認')).toHaveTextContent('承認 要件 済 設計 未 タスク 未')
  expect(item('タスク')).toHaveTextContent('タスク 12 / 26')
  expect(item('更新')).toHaveTextContent(`更新 ${formatUpdated(updatedAt)}`)
})

it('spec.json が読めないとき、段階と承認を「不明」と出す', () => {
  render(<SpecProgress spec={spec({ phase: null, approvals: null })} />)
  expect(item('段階')).toHaveTextContent('段階 不明')
  expect(item('承認')).toHaveTextContent('承認 要件 不明 設計 不明 タスク 不明')
})

it('承認が読めないときは、段階も「不明」と出す', () => {
  render(<SpecProgress spec={spec({ approvals: null })} />)
  expect(item('段階')).toHaveTextContent('段階 不明')
})

it('tasks.md が無いとき「タスクなし」と出し、数を出さない', () => {
  render(<SpecProgress spec={spec({ tasks: { state: 'none', done: 0, total: 0 } })} />)
  expect(item('タスク')).toHaveTextContent(/^タスク タスクなし$/)
  expect(item('タスク')).not.toHaveTextContent('/')
})

it('tasks.md から数えられないとき「不明」と出す', () => {
  render(<SpecProgress spec={spec({ tasks: { state: 'unknown', done: 0, total: 0 } })} />)
  expect(item('タスク')).toHaveTextContent(/^タスク 不明$/)
})

const smallSpec = (overrides: Partial<SpecSummary> = {}) =>
  spec({
    phase: 'requirements-generated',
    approvals: { requirements: true, design: false, tasks: false },
    tasks: { state: 'none', done: 0, total: 0 },
    change_size: 'small',
    ...overrides,
  })

it('小さな変更では、承認は要件だけを出し、タスクの代わりに規模を出す', () => {
  render(<SpecProgress spec={smallSpec()} />)
  expect(item('段階')).toHaveTextContent('段階 要件')
  expect(item('承認')).toHaveTextContent(/^承認 要件 済$/)
  expect(item('規模')).toHaveTextContent(/^規模 小さな変更（設計とタスクは書かない）$/)
  expect(screen.queryByText('タスク', { selector: '[data-label]' })).toBeNull()
  expect(item('更新')).toHaveTextContent(`更新 ${formatUpdated(updatedAt)}`)
})

it('小さな変更で要件が未承認なら「要件 未」と出す', () => {
  render(<SpecProgress spec={smallSpec({ approvals: { requirements: false, design: false, tasks: false } })} />)
  expect(item('承認')).toHaveTextContent(/^承認 要件 未$/)
})

it('小さな変更で spec.json の承認が読めないときは「要件 不明」と出す', () => {
  render(<SpecProgress spec={smallSpec({ phase: null, approvals: null })} />)
  expect(item('承認')).toHaveTextContent(/^承認 要件 不明$/)
  expect(item('規模')).toHaveTextContent('小さな変更')
})

it.each(['standard', 'large', null] as const)('規模が %s なら、今と同じ表示にする', (size) => {
  render(<SpecProgress spec={spec({ change_size: size })} />)
  expect(item('承認')).toHaveTextContent('承認 要件 済 設計 未 タスク 未')
  expect(item('タスク')).toHaveTextContent('タスク 12 / 26')
  expect(screen.queryByText('規模', { selector: '[data-label]' })).toBeNull()
})

it('規模の項目は、文の中でも折り返せる', () => {
  render(<SpecProgress spec={smallSpec()} />)
  expect(item('規模')).toHaveClass('min-w-0')
  expect(item('規模')).not.toHaveClass('whitespace-nowrap')
})

it('スマホ幅で折り返す', () => {
  render(<SpecProgress spec={spec()} />)
  const list = item('段階').parentElement!
  expect(list).toHaveClass('flex-wrap')
  expect(list).not.toHaveClass('whitespace-nowrap')
})
