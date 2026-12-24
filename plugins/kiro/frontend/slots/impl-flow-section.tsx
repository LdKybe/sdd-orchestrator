import { useEffect, useState } from 'react'

import type { ProjectSectionProps } from '@/plugin-host/types'
import { fetchImplFlow, type ImplFlow } from '../api'
import { ImplFlowSettings } from '../components/impl-flow-settings'

/**
 * プロジェクトの設定の画面の「実装の進め方」の欄。開くたびにファイルの今の値を読む。
 * 読み込みの間と読めなかったときは何も出さない
 */
export function ImplFlowSection({ project }: ProjectSectionProps) {
  const [flow, setFlow] = useState<{ project: string; value: ImplFlow } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchImplFlow(project.name, controller.signal).then(
      (value) => { if (!controller.signal.aborted) setFlow({ project: project.name, value }) },
      () => {},
    )
    return () => controller.abort()
  }, [project.name])

  if (flow?.project !== project.name) return null
  return <ImplFlowSettings key={project.name} project={project.name} initial={flow.value} />
}
