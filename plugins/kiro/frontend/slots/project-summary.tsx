import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import type { ProjectSectionProps } from '@/plugin-host/types'
import { fetchSpecs, fetchSteering, type SteeringFile } from '../api'
import { specsPath, steeringPath } from '../lib/specs'

type Loaded = { project: string; specs: number; steering: SteeringFile[] }

/**
 * プロジェクトの画面の「スペック」と「steering」の節: スペックは 1 件ずつ並べず一覧への入口と数 (アーカイブ済みを除く)、steering はファイルごとのリンク。
 * 部品に渡るのは project だけなので、描くときに自分で読む。読み込みの間は見出しだけ、
 * 読めなかったときは空 (本体の loader にあったときの .catch(() => []) と同じ)
 */
export function ProjectSummary({ project }: ProjectSectionProps) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    void Promise.all([
      fetchSpecs(project.name, signal).catch(() => []),
      fetchSteering(project.name, signal).catch(() => []),
    ]).then(([specs, steering]) => {
      if (!signal.aborted) setLoaded({ project: project.name, specs: specs.filter((spec) => spec.archived_at === null).length, steering })
    })
    return () => controller.abort()
  }, [project.name])

  const shown = loaded?.project === project.name ? loaded : null
  return (
    <>
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">スペック</h2>
        {shown && (
          <Link to={specsPath(project.name)}
            className="self-start text-sm font-medium underline underline-offset-4 hover:text-foreground">
            スペック {shown.specs} 件
          </Link>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="font-medium">steering</h2>
        {shown?.steering.length === 0 && <p className="text-sm text-muted-foreground">steering はありません</p>}
        {shown && shown.steering.length > 0 && (
          <ul className="flex flex-wrap gap-x-4 gap-y-2">
            {shown.steering.map((f) => (
              <li key={f.name} className="min-w-0">
                <Link to={steeringPath(project.name, f.name)}
                  className="text-sm font-medium break-all underline underline-offset-4 hover:text-foreground">
                  {f.name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
