import { describe, expect, it } from 'vitest'
import { baselinePath, phaseLabel, specPath, specsPath, steeringPath } from './specs'

describe('phaseLabel', () => {
  it('既知の段階を画面の言葉にする', () => {
    expect(phaseLabel('initialized')).toBe('初期化')
    expect(phaseLabel('requirements-generated')).toBe('要件')
    expect(phaseLabel('design-generated')).toBe('設計')
    expect(phaseLabel('tasks-generated')).toBe('タスク')
    expect(phaseLabel('implementation-complete')).toBe('実装完了')
  })

  it('知らない値はそのまま、null は「不明」', () => {
    expect(phaseLabel('something-new')).toBe('something-new')
    expect(phaseLabel(null)).toBe('不明')
  })
})

describe('アドレス', () => {
  it('スペック一覧、スペック、書類、steering のアドレスを組み立てる', () => {
    expect(specsPath('proj')).toBe('/projects/proj/specs')
    expect(specPath('proj', 'shop-cart')).toBe('/projects/proj/specs/shop-cart')
    expect(specPath('proj', 'shop-cart', 'design.md')).toBe('/projects/proj/specs/shop-cart/design.md')
    expect(steeringPath('proj', 'tech.md')).toBe('/projects/proj/steering/tech.md')
  })

  it('名前を URL の部品として符号化する', () => {
    expect(specsPath('my proj')).toBe('/projects/my%20proj/specs')
    expect(specPath('a/b', 's', 'x#.md')).toBe('/projects/a%2Fb/specs/s/x%23.md')
    expect(steeringPath('p?', 'a b.md')).toBe('/projects/p%3F/steering/a%20b.md')
  })
})

describe('正の書類のアドレス', () => {
  it('一覧・機能・書類のアドレスを組み立てる', () => {
    expect(baselinePath('proj')).toBe('/projects/proj/baseline')
    expect(baselinePath('proj', 'agent-roles')).toBe('/projects/proj/baseline/agent-roles')
    expect(baselinePath('proj', 'agent-roles', 'design.md')).toBe('/projects/proj/baseline/agent-roles/design.md')
  })

  it('エージェントを渡すと ?agent= が付く', () => {
    expect(baselinePath('proj', undefined, undefined, 'a1')).toBe('/projects/proj/baseline?agent=a1')
    expect(baselinePath('proj', 'f', undefined, 'a 1')).toBe('/projects/proj/baseline/f?agent=a%201')
    expect(baselinePath('proj', 'f', 'requirements.md', 'a1')).toBe('/projects/proj/baseline/f/requirements.md?agent=a1')
  })

  it('名前を URL の部品として符号化する', () => {
    expect(baselinePath('a/b', 'f?', 'x#.md')).toBe('/projects/a%2Fb/baseline/f%3F/x%23.md')
  })
})
