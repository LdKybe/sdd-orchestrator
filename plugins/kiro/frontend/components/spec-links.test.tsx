import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it } from 'vitest'

import { SpecLinks } from './spec-links'

afterEach(cleanup)

function show(specs: string[], agent?: string) {
  render(<MemoryRouter><SpecLinks project="my proj" specs={specs} agent={agent} rowItem={{ 'data-row-item': '' }} /></MemoryRouter>)
}

it('スペックが無ければ何も描かない', () => {
  show([])
  expect(screen.queryByRole('navigation')).toBeNull()
})

it('渡した順に、それぞれのスペックの画面へのリンクを出し、行の並びを数える印を付ける', () => {
  show(['cart', 'auth'])
  const nav = screen.getByRole('navigation', { name: 'この会話のスペック' })
  expect(nav).toHaveAttribute('data-row-item')
  expect(screen.getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])).toEqual([
    ['スペック: cart', '/projects/my%20proj/specs/cart'],
    ['スペック: auth', '/projects/my%20proj/specs/auth'],
  ])
})

it('エージェントの指定があれば、リンクにも付ける', () => {
  show(['cart'], 'a1')
  expect(screen.getByRole('link', { name: 'スペック: cart' })).toHaveAttribute('href', '/projects/my%20proj/specs/cart?agent=a1')
})
