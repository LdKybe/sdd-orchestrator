import { useLoaderData, useParams, type LoaderFunctionArgs } from 'react-router'

import { DocView } from '../components/doc-view'
import { fetchSteering, fetchSteeringFile, type SpecDocument, type SteeringFile } from '../api'
import { NotFound } from '../components/not-found'
import { catchNotFound, isNotFound, type NotFoundData } from '../lib/not-found'
import { steeringPath } from '../lib/specs'

type SteeringData = { files: SteeringFile[]; document: SpecDocument }

/**
 * steering の画面の読み出し。steering の一覧と、`:name` のファイルの本文を並行して取る。
 * 404 (ファイルが無い) は投げずに印にし、画面の中で「見つかりません」を出す
 */
// loader はページと同じファイルが公開する。プラグインの宣言 (index.tsx) とページのテストが登録する
// oxlint-disable-next-line react/only-export-components
export async function steeringLoader({ params, request }: LoaderFunctionArgs): Promise<SteeringData | NotFoundData> {
  const project = params.project!
  return catchNotFound(async () => {
    const [files, document] = await Promise.all([
      fetchSteering(project, request.signal),
      fetchSteeringFile(project, params.name!, request.signal),
    ])
    return { files, document }
  })
}

/**
 * steering の画面: ほかの steering のファイルへの切り替えと、本文を、スペックの書類と同じ表示で出す (3.2、3.3)。
 * 読むだけで、書き換える操作は置かない (7.1)
 */
export function SteeringPage() {
  const data = useLoaderData() as SteeringData | NotFoundData
  const { project } = useParams() as { project: string }
  if (isNotFound(data)) return <NotFound project={project} />
  const { files, document } = data
  const documents = files.map((f) => ({ name: f.name, to: steeringPath(project, f.name) }))

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4 md:p-6">
        <header className="flex min-w-0 flex-col gap-2">
          <h1 className="min-w-0 break-all text-xl font-semibold tracking-tight">steering</h1>
        </header>
        <DocView documents={documents} current={document.name} text={document.text} />
      </div>
    </div>
  )
}
