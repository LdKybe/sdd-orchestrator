import { useEffect, useState } from 'react'

import { useSpecScreensHost, type SpecTarget } from './host'

/** スペックを進めている会話を引いた結果。loaded の target は、居なければ null */
export type TargetState = { status: 'loading' } | { status: 'failed' } | { status: 'loaded'; target: SpecTarget | null }

/**
 * スペックを進めている会話。画面を描いたあとに取りに行く。プロジェクトやスペックが変わったら取り直し、
 * 前の結果と遅れて届いた結果は使わない (取り直している間は loading)。attempt を変えても取り直す
 */
export function useSpecTarget(project: string, spec: string, agent?: string, attempt = 0): TargetState {
  const { fetchTarget } = useSpecScreensHost()
  const key = JSON.stringify([project, spec, agent ?? '', attempt])
  const [state, setState] = useState<{ key: string; value: TargetState } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    const settle = (value: TargetState) => { if (!controller.signal.aborted) setState({ key, value }) }
    fetchTarget(project, spec, agent, controller.signal).then(
      (target) => settle({ status: 'loaded', target }),
      () => settle({ status: 'failed' }),
    )
    return () => controller.abort()
  }, [fetchTarget, project, spec, agent, key])
  return state?.key === key ? state.value : { status: 'loading' }
}
