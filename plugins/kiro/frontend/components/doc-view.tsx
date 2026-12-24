import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Prose } from '@/components/markdown'
import { cn } from '@/lib/utils'

type DocViewProps = {
  /** 切り替えられる書類。表示の順。label があればリンクの文字にし、無ければ name を出す */
  documents: { name: string; to: string; label?: string }[]
  /** いま表示している書類の名前 */
  current: string
  /** 本文の Markdown (children を渡したときは使わない) */
  text?: string
  /** 本文の代わりに置く中身 (スペックの QA の記録の回答欄など) */
  children?: ReactNode
}

/**
 * 書類の切り替えと、Markdown の本文を表示する (スペックの書類と steering で共通)。
 * children を渡したときは、本文の代わりにそれを置く (切り替えの列は同じ)。
 * 本文や中身の枠には overflow を付けない (中身の sticky な要素が、画面のスクロールする枠に留まるようにする)。
 * 状態は持たない。切り替えはアドレスを変えるだけで、読み直しは loader が行う。
 */
export function DocView({ documents, current, text = '', children }: DocViewProps) {
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <nav aria-label="ドキュメント" className="min-w-0 border-b">
        {/* 画面より長いときは、この列だけを横にスクロールさせる */}
        <ul className="-mb-px flex gap-1 overflow-x-auto">
          {documents.map((d) => {
            const isCurrent = d.name === current
            return (
              <li key={d.name} className="shrink-0">
                <Link to={d.to} aria-current={isCurrent ? 'page' : undefined}
                  className={cn('block whitespace-nowrap border-b-2 px-3 py-2 text-sm',
                    isCurrent ? 'border-foreground font-medium' : 'border-transparent text-muted-foreground hover:text-foreground')}>
                  {d.label ?? d.name}
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>
      {/* 長い語や URL で幅を広げない。折り返しは break-word だけにする(anywhere は表のセルまで縮めてしまう)。
          表・図・コードは Prose と Mermaid がそれぞれの枠の中で横スクロールにする。
          表の列には読める最小幅を持たせる(スマホ幅で、列が数文字ごとに折り返されるのを防ぐ) */}
      {children !== undefined
        ? <div className="min-w-0">{children}</div>
        : <article className="min-w-0 break-words [&_:is(th,td)]:min-w-[7em]">
          <Prose>{text}</Prose>
        </article>}
    </div>
  )
}
