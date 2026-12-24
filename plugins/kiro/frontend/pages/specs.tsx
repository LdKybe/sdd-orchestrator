import { BookOpen, FileText } from 'lucide-react'
import { Link, useLoaderData, useParams, useSearchParams, type LoaderFunctionArgs } from 'react-router'

import { SpecProgress } from '../components/spec-progress'
import { WaitBadges } from '../components/wait-badges'
import { fetchSpecs, type SpecSummary } from '../api'
import { NotFound } from '../components/not-found'
import { catchNotFound, isNotFound, type NotFoundData } from '../lib/not-found'
import { baselinePath, specPath, specsPath, workAgent } from '../lib/specs'
import { cn } from '@/lib/utils'

/** スペック一覧の読み出し。404 (プロジェクトが無い) は投げずに印にし、画面の中で「見つかりません」を出す */
// loader はページと同じファイルが公開する。プラグインの宣言 (index.tsx) とページのテストが登録する
// oxlint-disable-next-line react/only-export-components
export const specsLoader = ({ params, request }: LoaderFunctionArgs): Promise<SpecSummary[] | NotFoundData> =>
  catchNotFound(() => fetchSpecs(params.project!, request.signal))

/**
 * プロジェクトのスペック一覧: 受け取った順 (承認待ちか回答待ちの物が先、それぞれの中は更新の新しい順) に、
 * 名前・待ち・進み具合を並べる。はじめは進行中の物だけで、`?view=archived` ならアーカイブ済みの物だけ。読むだけで、書き換える操作は置かない
 */
export function SpecsPage() {
  const data = useLoaderData() as SpecSummary[] | NotFoundData
  const { project } = useParams() as { project: string }
  const archived = useSearchParams()[0].get('view') === 'archived'
  if (isNotFound(data)) return <NotFound project={project} />
  const specs = data.filter((spec) => (spec.archived_at !== null) === archived)

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4 md:p-6">
        {/* 見出しの行。正の書類の一覧へのリンクは短い名前で、題の右に置く (1.3、1.4)。一覧の行には触らない */}
        <div className="flex min-w-0 items-baseline justify-between gap-2">
          <h1 className="text-xl font-semibold tracking-tight">スペック</h1>
          <Link to={baselinePath(project)}
            className="flex shrink-0 items-center gap-1 text-sm font-medium text-muted-foreground underline underline-offset-4 hover:text-foreground">
            <BookOpen className="size-4" aria-hidden="true" />
            ドキュメント
          </Link>
        </div>
        <nav aria-label="表示するスペック" className="flex gap-1 border-b">
          <ViewLink to={specsPath(project)} current={!archived}>進行中</ViewLink>
          <ViewLink to={specsPath(project, true)} current={archived}>アーカイブ済み</ViewLink>
        </nav>
        {specs.length === 0 ? (
          <p className="rounded-xl border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
            {archived ? 'アーカイブ済みのスペックはありません' : 'スペックはありません'}
          </p>
        ) : (
          <ul className="flex flex-col gap-3">
            {specs.map((spec) => (
              // スペック 1 つに行は 1 つなので、鍵は名前
              <li key={spec.name}>
                {/* 会話の作業用フォルダから読んだ作業中の行だけ、そのフォルダを開く会話の指定を付ける。
                    作業用フォルダの無い会話の行は本体から読んでいるので、本体を開く */}
                <Link to={specPath(project, spec.name, undefined, workAgent(spec.work))}
                  className="flex min-w-0 flex-col gap-2 rounded-xl border bg-card p-4 transition-colors hover:bg-muted/60">
                  <span className="flex min-w-0 items-start gap-2 font-medium">
                    <FileText className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                    {/* 長い名前は折り返し、横にはみ出さない */}
                    <span className="min-w-0 break-all">{spec.name}</span>
                  </span>
                  {spec.work && (
                    <span className="min-w-0 self-start break-all rounded-md bg-amber-500/15 px-2 py-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">
                      作業中 · {spec.work.title}
                    </span>
                  )}
                  <WaitBadges waits={spec.waits} />
                  <SpecProgress spec={spec} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

/** 一覧の切り替え (書類の切り替えの列と同じ見た目) */
function ViewLink({ to, current, children }: { to: string; current: boolean; children: string }) {
  return (
    <Link to={to} aria-current={current ? 'page' : undefined}
      className={cn('-mb-px border-b-2 px-3 py-2 text-sm',
        current ? 'border-foreground font-medium' : 'border-transparent text-muted-foreground hover:text-foreground')}>
      {children}
    </Link>
  )
}
