import { expect, test } from 'vitest'

import { branchy, clamp, countdown, doubled, label, long, Walker, wide } from './calc'

test('clamp', () => {
  expect(clamp(1, 2, 5)).toBe(2)
  expect(clamp(2, 2, 5)).toBe(2)
  expect(clamp(9, 2, 5)).toBe(5)
  expect(clamp(5, 2, 5)).toBe(5)
  expect(clamp(3, 2, 5)).toBe(3)
})

test('label', () => {
  expect(label(50)).toBe('big')
  expect(label(1)).toBe('small')
})

test('countdown', () => {
  expect(countdown(3)).toBe(0)
})

test('doubled', () => {
  expect(doubled(2)).toBe(4)
})

test('wide, walk, branchy, long', () => {
  expect(wide(1, 1, 1, 1, 1, 1)).toBe(6)
  expect(new Walker().walk([[[1, 0], []], []])).toEqual([1, 0])
  expect([1, 2, 3, 4, 5].map(branchy)).toEqual(['a', 'b', 'c', 'd', 'e'])
  expect(long(0)).toBe(6)
})
