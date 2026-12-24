// kiro の画面のテストの設定。scripts/host test frontend が、.host/app/frontend で使う。
//
// web の設定(.host/app/frontend/vite.config.ts)に、次の 3 つを加える。
// - 集めるテストを kiro の物だけにする
// - シンボリックリンクを、リンクの先の場所に置き換えずに扱う(.host/app/plugins/kiro は plugins/kiro への
//   リンクで、置き換えると、vitest がテストのファイルを見つけられない)
// - web の Lean のモデルのビルド(globalSetup)を外す。kiro の画面のテストは使わない
import path from 'node:path'
import type { ViteUserConfig } from 'vitest/config'

import base from '../.host/app/frontend/vite.config.ts'

const config: ViteUserConfig = {
  ...base,
  root: path.resolve(import.meta.dirname, '../.host/app/frontend'),
  resolve: { ...base.resolve, preserveSymlinks: true },
  test: {
    ...base.test,
    globalSetup: [],
    include: ['../plugins/kiro/frontend/**/*.test.{ts,tsx}'],
  },
}

export default config
