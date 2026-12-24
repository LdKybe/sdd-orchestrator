import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { UnsavedMark } from './qa-marks'
import type { UnsavedKind } from '../lib/qa-answers'

afterEach(cleanup)

describe('UnsavedMark', () => {
  it.each<[UnsavedKind, string]>([
    ['waiting', '保存待ち'],
    ['failed', '保存できませんでした'],
    ['conflict', '競合'],
  ])('%s は「%s」の文字とアイコンで出す', (kind, text) => {
    const { container } = render(<UnsavedMark kind={kind} />)
    const label = screen.getByText(text)
    expect(label).toHaveAttribute('data-unsaved', kind)
    // 色だけに頼らない: 文字に加えて形 (アイコン) も出す。アイコンは読み上げない
    const icon = container.querySelector('svg')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('種類ごとに違うアイコンを出す', () => {
    const shapes = (['waiting', 'failed', 'conflict'] as const).map(kind => {
      const { container } = render(<UnsavedMark kind={kind} />)
      const shape = container.querySelector('svg')?.getAttribute('class') ?? ''
      cleanup()
      return shape
    })
    expect(new Set(shapes).size).toBe(3)
  })
})
