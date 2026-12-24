// kiro の画面の試験の準備のファイル(scripts/vitest.config.ts の setupFiles)。web の準備のファイルのあとに読む。
// Testing Library の findBy・waitFor の待ち時間の上限を、vi.waitFor と同じ値にする。
import { configure } from '@testing-library/react'

import { WAIT_LIMIT } from './waits'

configure({ asyncUtilTimeout: WAIT_LIMIT })
