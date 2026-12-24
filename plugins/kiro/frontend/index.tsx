import { BookOpen, FileText, MessageSquareText } from 'lucide-react'

import type { PluginCrumb, PluginModule } from '@/plugin-host/types'
import { BaselinePage, baselineLoader } from './pages/baseline'
import { BaselineFeaturePage, baselineFeatureLoader } from './pages/baseline-feature'
import { withWebChat } from './host/web-chat'
import { QaPage, qaLoader, QaSpecPage, qaSpecLoader } from './pages/qa'
import { SpecPage, specLoader } from './pages/spec'
import { SpecsPage, specsLoader } from './pages/specs'
import { SteeringPage, steeringLoader } from './pages/steering'
import { ImplFlowSection } from './slots/impl-flow-section'
import { LeanSection } from './slots/lean-section'
import { ProjectSummary } from './slots/project-summary'
import { QaToggle } from './slots/qa-button'
import { useQaSummary } from './slots/qa-summary'

/** スペックの画面のパンくず: プロジェクト / スペック (一覧へのリンク) / スペックの名前。to はプロジェクトからの相対 */
const specCrumbs = (params: Record<string, string | undefined>): PluginCrumb[] =>
  [{ label: 'スペック', to: 'specs' }, { label: params.spec ?? '' }]

/** QA の回答の画面のパンくず: プロジェクト / QA (一覧へのリンク) / スペックの名前 */
const qaCrumbs = (params: Record<string, string | undefined>): PluginCrumb[] =>
  [{ label: 'QA', to: 'qa' }, { label: params.spec ?? '' }]

/** 正の書類の機能の画面のパンくず: プロジェクト / ドキュメント (一覧へのリンク) / 機能の名前 */
const baselineCrumbs = (params: Record<string, string | undefined>): PluginCrumb[] =>
  [{ label: 'ドキュメント', to: 'baseline' }, { label: params.feature ?? '' }]

// 書類の有り無しの 2 つの道筋で同じ部品を使う (書類を切り替えても、画面の状態と引いた会話を保つ)
const Spec = withWebChat(SpecPage)
const BaselineFeature = withWebChat(BaselineFeaturePage)

/**
 * kiro のプラグインの画面のコード: スペックの一覧・スペック (書類の指定の有無)・ステアリング・ドキュメント (一覧と機能) の画面、
 * プロジェクトの画面の「スペック」「steering」の節 (summary)、設定の画面の「実装の進め方」(impl-flow) と「Lean による証明」(lean)、
 * 会話の画面の入力欄の上の行に出す、スペックへのリンクと QA に答える画面へのボタン (qa。横のパネルは出さない)、
 * 会話を開始する画面の「統括を開始」(orchestration)、
 * サイドバーの「スペック」の印 (本体にあったときと同じ書類の印)。パンくずの文言は本体にあったときと同じ
 */
const plugin: PluginModule = {
  pages: {
    specs: { Component: withWebChat(SpecsPage), loader: specsLoader, crumbs: () => [{ label: 'スペック' }] },
    spec: { Component: Spec, loader: specLoader, crumbs: specCrumbs },
    'spec-doc': { Component: Spec, loader: specLoader, crumbs: specCrumbs },
    qa: { Component: withWebChat(QaPage), loader: qaLoader, crumbs: () => [{ label: 'QA' }] },
    'qa-spec': { Component: withWebChat(QaSpecPage), loader: qaSpecLoader, crumbs: qaCrumbs },
    // ステアリングには一覧の画面が無いので、「steering」の段はリンクにしない
    steering: { Component: SteeringPage, loader: steeringLoader, crumbs: (params) => [{ label: 'steering' }, { label: params.name ?? '' }] },
    baseline: { Component: withWebChat(BaselinePage), loader: baselineLoader, crumbs: () => [{ label: 'ドキュメント' }] },
    'baseline-feature': { Component: BaselineFeature, loader: baselineFeatureLoader, crumbs: baselineCrumbs },
    'baseline-doc': { Component: BaselineFeature, loader: baselineFeatureLoader, crumbs: baselineCrumbs },
  },
  sections: { summary: ProjectSummary, 'impl-flow': ImplFlowSection, lean: LeanSection },
  chatPanels: { qa: { Toggle: QaToggle, useSummary: useQaSummary } },
  starts: {
    orchestration: {
      description: 'エージェントがほかのエージェントを呼び出し、要件から実装まで進めます。',
      opening: '/kiro:orchestration',
      worktree: true,
    },
  },
  icons: { documents: BookOpen, specs: FileText, qa: MessageSquareText },
}
export default plugin
