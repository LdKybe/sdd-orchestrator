import { BookOpen } from 'lucide-react'
import { Link, useLoaderData, useParams, type LoaderFunctionArgs } from 'react-router'

import { fetchBaselineFeatures, type BaselineFeature } from '../api'
import { NotFound } from '../components/not-found'
import { catchNotFound, isNotFound, type NotFoundData } from '../lib/not-found'
import { baselinePath } from '../lib/specs'

/** agent は `?agent=<id>` で開いたときの読み先の会話 (その作業用フォルダの写しを読む) */
type BaselineListData = { features: BaselineFeature[]; agent: string | undefined }

/**
 * 正の書類の一覧の読み出し。`?agent=` があればその会話の作業用フォルダの写しを読む。
 * 404 (プロジェクトが無い) は投げずに印にし、画面の中で「見つかりません」を出す
 */
// loader はページと同じファイルが公開する。プラグインの宣言 (index.tsx) とページのテストが登録する
// oxlint-disable-next-line react/only-export-components
export const baselineLoader = ({ params, request }: LoaderFunctionArgs): Promise<BaselineListData | NotFoundData> =>
  catchNotFound(async () => {
    const agent = new URL(request.url).searchParams.get('agent') || undefined
    return { features: await fetchBaselineFeatures(params.project!, request.signal, agent), agent }
  })

/** 正の書類の一覧「ドキュメント」: 機能を名前の順に、名前と題で並べる。読むだけで、書き換える操作は置かない (4.1) */
export function BaselinePage() {
  const data = useLoaderData() as BaselineListData | NotFoundData
  const { project } = useParams() as { project: string }
  if (isNotFound(data)) return <NotFound project={project} />
  const { features, agent } = data

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4 md:p-6">
        <h1 className="text-xl font-semibold tracking-tight">ドキュメント</h1>
        {/* 正の書類が 1 つも無いときの専用の表示は置かない (Q-01 で選ばれなかった) */}
        <ul className="flex flex-col gap-3">
          {features.map((feature) => (
            <li key={feature.name}>
              <Link to={baselinePath(project, feature.name, undefined, agent)}
                className="flex min-w-0 flex-col gap-1 rounded-xl border bg-card p-4 transition-colors hover:bg-muted/60">
                <span className="flex min-w-0 items-start gap-2 font-medium">
                  <BookOpen className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                  {/* 長い名前は折り返し、横にはみ出さない (5.1) */}
                  <span className="min-w-0 break-all">{feature.name}</span>
                </span>
                {feature.title && (
                  <span className="min-w-0 pl-6 text-sm text-muted-foreground [overflow-wrap:anywhere]">{feature.title}</span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
