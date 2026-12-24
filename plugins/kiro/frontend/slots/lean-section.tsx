import { useEffect, useState } from 'react'

import type { ProjectSectionProps } from '@/plugin-host/types'
import { fetchLeanSetting, type LeanSetting } from '../api'
import { LeanSettings } from '../components/lean-settings'

/**
 * プロジェクトの設定の画面の「Lean による証明」の欄。開くたびにファイルの今の値を読む。
 * 読み込みの間と読めなかったときは何も出さない
 */
export function LeanSection({ project }: ProjectSectionProps) {
  const [setting, setSetting] = useState<{ project: string; value: LeanSetting } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchLeanSetting(project.name, controller.signal).then(
      (value) => { if (!controller.signal.aborted) setSetting({ project: project.name, value }) },
      () => {},
    )
    return () => controller.abort()
  }, [project.name])

  if (setting?.project !== project.name) return null
  return <LeanSettings key={project.name} project={project.name} initial={setting.value} />
}
