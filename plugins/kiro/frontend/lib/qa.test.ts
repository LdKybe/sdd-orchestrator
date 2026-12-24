import { afterEach, describe, expect, it, type MockInstance, vi } from 'vitest'

import { http, server } from '@/test/msw'
import {
  fetchProjectQa, fetchSpecOwner, saveProjectQaAnswer,
  type QaBroken, type QaQuestion, type QaRecord, type QaStatus,
} from '../api'
import {
  answeredMessage, choiceMark, choiceMarkClass, choiceRowClass, conclusionLine, markdownList, problemText, projectQaSource, qaCounts,
  sameSelection, toggle,
} from './qa'

function question(id: string, status: QaStatus): QaQuestion {
  return {
    kind: 'question', id, title: `件名 ${id}`, status, select: null, background: '', question: '', why: '', choices: [],
    recommendation: '', answer: '', conclusion: '', history: [], rev: '1',
  }
}

const broken = (id: string): QaBroken => ({ kind: 'broken', id, file: `${id}.yaml`, problems: [], text: 'status: [' })

const record = (questions: QaRecord['questions']): QaRecord =>
  ({ path: '.kiro/specs/a/qa', interview: null, interview_problems: [], questions })

describe('qaCounts', () => {
  it('状況ごとに数え、回答済(変更)は回答済に含める', () => {
    const questions = [
      question('Q-01', '未回答'), question('Q-02', '未回答'), question('Q-03', '回答済'),
      question('Q-04', '回答済(変更)'), question('Q-05', '確定'), question('Q-06', '取り下げ'),
    ]
    expect(qaCounts(questions)).toEqual({ unanswered: 2, answered: 2, confirmed: 1, withdrawn: 1 })
    // 読めない質問は、どの状況にも数えない
    expect(qaCounts([...questions, broken('Q-07')])).toEqual({ unanswered: 2, answered: 2, confirmed: 1, withdrawn: 1 })
    expect(qaCounts([])).toEqual({ unanswered: 0, answered: 0, confirmed: 0, withdrawn: 0 })
  })
})

describe('conclusionLine (一覧と閉じた見出しの結論の一文)', () => {
  const withConclusion = (status: QaStatus, conclusion: string): QaQuestion => ({ ...question('Q-01', status), conclusion })

  it('答えが要る質問 (未回答・回答済・回答済(変更)) は、結論が書かれていても出さない (null)', () => {
    for (const status of ['未回答', '回答済', '回答済(変更)'] as const) {
      expect(conclusionLine(withConclusion(status, '決めたこと'))).toBeNull()
      expect(conclusionLine(withConclusion(status, ''))).toBeNull()
    }
  })

  it('決着した質問 (確定・取り下げ) で結論が空 (空白だけを含む) なら、書かれていないことを表す空の文字列', () => {
    for (const status of ['確定', '取り下げ'] as const) {
      expect(conclusionLine(withConclusion(status, ''))).toBe('')
      expect(conclusionLine(withConclusion(status, ' \n\t '))).toBe('')
    }
  })

  it('決着した質問で結論があれば、前後の空白を除いた文をそのまま返す (中の改行は残し、省略しない)', () => {
    expect(conclusionLine(withConclusion('確定', '  一覧を上に置く\n'))).toBe('一覧を上に置く')
    expect(conclusionLine(withConclusion('取り下げ', '\n別の質問にまとめた。\n理由は Q-02 を参照  '))).toBe('別の質問にまとめた。\n理由は Q-02 を参照')
    const long = 'あ'.repeat(500)
    expect(conclusionLine(withConclusion('確定', long))).toBe(long)
  })
})

describe('answeredMessage', () => {
  const path = '.kiro/specs/shop-cart/qa'

  it('回答と変更を分けた行を作り、場所は面談のフォルダを示す。読めない質問は数えない', () => {
    const questions = [
      question('Q-01', '回答済'), question('Q-02', '回答済(変更)'), question('Q-03', '回答済'),
      question('Q-04', '未回答'), question('Q-05', '確定'), broken('Q-06'),
    ]
    expect(answeredMessage(path, questions)).toBe(
      'QA ファイルに回答しました: .kiro/specs/shop-cart/qa\n- 回答: Q-01, Q-03\n- 回答を変更: Q-02',
    )
  })

  it('該当の無い行は省く', () => {
    expect(answeredMessage(path, [question('Q-01', '回答済')]))
      .toBe('QA ファイルに回答しました: .kiro/specs/shop-cart/qa\n- 回答: Q-01')
    expect(answeredMessage(path, [question('Q-02', '回答済(変更)')]))
      .toBe('QA ファイルに回答しました: .kiro/specs/shop-cart/qa\n- 回答を変更: Q-02')
  })

  it('回答した質問が無ければ null', () => {
    expect(answeredMessage(path, [])).toBeNull()
    expect(answeredMessage(path, [question('Q-01', '未回答'), question('Q-02', '確定'), question('Q-03', '取り下げ')])).toBeNull()
  })

  it('1 行目は設計書の送信メッセージの文面と一致する', () => {
    const first = answeredMessage(path, [question('Q-01', '回答済')])?.split('\n')[0]
    expect(first).toBe(`QA ファイルに回答しました: ${path}`)
  })
})

describe('QA の通信', () => {
  /** 試験が並べた答え (届いた順に MSW が返す) */
  const queued: Response[] = []
  /** 渡した道筋と fetch の指定。keepalive は通信に載らない fetch の指定なので、fetch を差し替えずに素通しで見る */
  let fetchMock: MockInstance<typeof fetch> | undefined
  const stub = () => {
    fetchMock = vi.spyOn(globalThis, 'fetch')
    server.use(http.all('*', () => queued.shift()))
  }
  const reply = (status: number, body: unknown) => { queued.push(Response.json(body, { status })) }
  const saved = question('Q-01', '回答済')

  afterEach(() => {
    queued.length = 0
    fetchMock?.mockRestore()
  })

  it('fetchProjectQa はプロジェクトとスペックの名前で読む', async () => {
    stub()
    const doc = record([])
    reply(200, doc)
    await expect(fetchProjectQa('my proj', 'a')).resolves.toEqual(doc)
    expect(fetchMock!.mock.calls[0][0]).toBe('/api/plugins/kiro/projects/my%20proj/specs/a/qa')
  })

  it('saveProjectQaAnswer はパスを送らず、回答・選択・base_rev を PUT で送る', async () => {
    stub()
    reply(200, saved)
    await expect(saveProjectQaAnswer('proj', 'a', 'Q-01', { answer: '答え', selected: ['B'] }, 'r0'))
      .resolves.toEqual({ kind: 'saved', question: saved })
    const [url, init] = fetchMock!.mock.calls[0]
    expect(url).toBe('/api/plugins/kiro/projects/proj/specs/a/qa/answers/Q-01')
    expect(init?.method).toBe('PUT')
    expect(JSON.parse(String(init?.body))).toEqual({ answer: '答え', selected: ['B'], base_rev: 'r0' })
    expect(init?.keepalive).toBeFalsy()
    reply(200, saved)
    await saveProjectQaAnswer('proj', 'a', 'Q-01', { answer: '答え', selected: null }, 'r0', true)
    expect(fetchMock!.mock.calls[1][1]?.keepalive).toBe(true)
  })

  it('saveProjectQaAnswer も食い違いの 409 だけを conflict にし、作業中の 409 とほかの失敗は例外にする', async () => {
    stub()
    reply(409, { detail: 'running' })
    await expect(saveProjectQaAnswer('proj', 'a', 'Q-01', { answer: 'a', selected: null }, 'r')).rejects.toThrow('running')
    reply(409, { detail: 'conflict', current: saved })
    await expect(saveProjectQaAnswer('proj', 'a', 'Q-01', { answer: 'a', selected: null }, 'r'))
      .resolves.toEqual({ kind: 'conflict', current: saved })
    reply(422, { detail: 'unknown choice: Z' })
    await expect(saveProjectQaAnswer('proj', 'a', 'Q-01', { answer: 'a', selected: ['Z'] }, 'r')).rejects.toThrow('unknown choice: Z')
  })

  it('fetchSpecOwner はスペックの担当を引き、エージェントの指定を付けられる', async () => {
    stub()
    const owner = { agent: 'a1', name: '設計者', ended: false }
    reply(200, { owner })
    await expect(fetchSpecOwner('proj', 'a')).resolves.toEqual(owner)
    expect(fetchMock!.mock.calls[0][0]).toBe('/api/plugins/kiro/projects/proj/specs/a/owner')
    reply(200, { owner: null })
    await expect(fetchSpecOwner('proj', 'a', undefined, 'a1')).resolves.toBeNull()
    expect(fetchMock!.mock.calls[1][0]).toBe('/api/plugins/kiro/projects/proj/specs/a/owner?agent=a1')
  })
})

describe('QaSource', () => {
  /** 試験が並べた答え (届いた順に MSW が返す) */
  const queued: Response[] = []
  /** 渡した道筋と fetch の指定。keepalive は通信に載らない fetch の指定なので、fetch を差し替えずに素通しで見る */
  let fetchMock: MockInstance<typeof fetch> | undefined
  const stub = () => {
    fetchMock = vi.spyOn(globalThis, 'fetch')
    server.use(http.all('*', () => queued.shift()))
  }
  const saved = question('Q-01', '回答済')
  const doc = record([saved])

  afterEach(() => {
    queued.length = 0
    fetchMock?.mockRestore()
  })

  it('プロジェクトの相手は、プロジェクト単位の口で読み書きし、パスはスペックの名前から組み立てる', async () => {
    stub()
    const source = projectQaSource('proj', 'a')
    expect(source.path).toBe('.kiro/specs/a/qa')
    queued.push(Response.json(doc))
    await expect(source.read()).resolves.toEqual(doc)
    expect(fetchMock!.mock.calls[0][0]).toBe('/api/plugins/kiro/projects/proj/specs/a/qa')
    queued.push(Response.json(saved))
    await expect(source.save('Q-01', { answer: '答え', selected: null }, 'r0')).resolves.toEqual({ kind: 'saved', question: saved })
    const [url, init] = fetchMock!.mock.calls[1]
    expect(url).toBe('/api/plugins/kiro/projects/proj/specs/a/qa/answers/Q-01')
    expect(JSON.parse(String(init?.body))).toEqual({ answer: '答え', selected: null, base_rev: 'r0' })
  })
})

describe('toggle (選び直しの規則)', () => {
  it('1 つだけ: 別の選択肢は前の選択と置き換え、選んでいる選択肢は外す', () => {
    expect(toggle([], 'A', 'single')).toEqual(['A'])
    expect(toggle(['A'], 'B', 'single')).toEqual(['B'])
    expect(toggle(['B'], 'B', 'single')).toEqual([])
  })

  it('複数可: 足すと選択肢の順に並べ、選んでいる選択肢は外す', () => {
    const order = ['A', 'C', 'B']
    expect(toggle([], 'B', 'multi', order)).toEqual(['B'])
    expect(toggle(['B'], 'A', 'multi', order)).toEqual(['A', 'B'])
    expect(toggle(['A', 'B'], 'C', 'multi', order)).toEqual(['A', 'C', 'B'])
    expect(toggle(['A', 'C', 'B'], 'C', 'multi', order)).toEqual(['A', 'B'])
  })

  it('もとの並びを書き換えない', () => {
    const selected = ['A']
    toggle(selected, 'B', 'multi', ['A', 'B'])
    toggle(selected, 'A', 'single')
    expect(selected).toEqual(['A'])
  })
})

describe('選択肢の行と印の見た目', () => {
  it('印は、1 つだけと選択肢の無い質問では丸、複数可では四角にする', () => {
    expect(choiceMark('single')).toBe('round')
    expect(choiceMark(null)).toBe('round')
    expect(choiceMark('multi')).toBe('square')
  })

  it('丸の印は角を丸め、四角の印は丸めない。どちらも押せる行の中で縮まない', () => {
    expect(choiceMarkClass('single')).toContain('rounded-full')
    expect(choiceMarkClass(null)).toContain('rounded-full')
    expect(choiceMarkClass('multi')).not.toContain('rounded-full')
    for (const select of ['single', 'multi', null] as const) expect(choiceMarkClass(select)).toContain('shrink-0')
  })

  it('行は 44px 以上の高さを取り、行ごとの枠は付けない (枠は行を囲む側が持つ)', () => {
    expect(choiceRowClass).toContain('min-h-11')
    expect(choiceRowClass.split(' ')).not.toContain('border')
    expect(choiceRowClass).toContain('has-checked:')
  })
})

describe('sameSelection', () => {
  it('並びによらず、同じ記号の組なら同じとみなす', () => {
    expect(sameSelection(['A', 'C'], ['C', 'A'])).toBe(true)
    expect(sameSelection([], [])).toBe(true)
    expect(sameSelection(['A'], ['A', 'B'])).toBe(false)
    expect(sameSelection(['A', 'B'], ['A', 'C'])).toBe(false)
  })
})

describe('面談の記録の表示に使う文面', () => {
  it('markdownList は項目ごとに箇条書きにし、項目の中の改行は同じ項目の続きとして字下げする', () => {
    expect(markdownList(['1 つめ', '2 行の\n項目', '  前後の空白  '])).toBe('- 1 つめ\n- 2 行の\n  項目\n- 前後の空白')
    expect(markdownList([])).toBe('')
  })

  it('problemText はファイル・項目・内容を「: 」でつなぎ、項目が無ければ省く', () => {
    expect(problemText({ file: 'Q-01.yaml', field: 'status', message: '値が違います', severity: 'error' }))
      .toBe('Q-01.yaml: status: 値が違います')
    expect(problemText({ file: 'interview.yaml', field: '', message: '読み込めません', severity: 'notice' }))
      .toBe('interview.yaml: 読み込めません')
  })
})
