// kiro の画面のテストの設定。scripts/host test frontend が、.host/app/frontend で使う。
//
// web の設定(.host/app/frontend/vite.config.ts)に、次の 5 つを加える。
// - 集めるテストを kiro の物だけにする
// - シンボリックリンクを、リンクの先の場所に置き換えずに扱う(.host/app/plugins/kiro は plugins/kiro への
//   リンクで、置き換えると、vitest がテストのファイルを見つけられない)
// - web の Lean のモデルのビルド(globalSetup)を外す。kiro の画面のテストは使わない
// - web の準備のファイルのあとに、kiro の準備のファイル(plugins/kiro/frontend/test/setup.ts)も読む。
//   vitest は準備のファイルを、リンクの先の場所で読むので、読んでよい場所(server.fs.allow)に plugins/kiro を足す
// - 各テストの前後の処理(afterEach など)の上限を、テスト 1 つの上限と同じ 30 秒にする。前後の処理の中でも
//   表示を待つので、既定の 10 秒では、待ち時間の上限(20 秒)より先に切れる
import path from 'node:path'
import type { ViteUserConfig } from 'vitest/config'

import base from '../.host/app/frontend/vite.config.ts'

const config: ViteUserConfig = {
  ...base,
  root: path.resolve(import.meta.dirname, '../.host/app/frontend'),
  resolve: { ...base.resolve, preserveSymlinks: true },
  server: { ...base.server, fs: { allow: [...(base.server?.fs?.allow ?? []), path.resolve(import.meta.dirname, '../plugins/kiro')] } },
  test: {
    ...base.test,
    globalSetup: [],
    setupFiles: ['src/test/setup.ts', '../plugins/kiro/frontend/test/setup.ts'],
    hookTimeout: 30_000,
    include: ['../plugins/kiro/frontend/**/*.test.{ts,tsx}'],
  },
}

export default config
