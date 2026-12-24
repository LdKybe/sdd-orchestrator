import { createContext, useContext } from 'react'

/** スペックを進めている会話。session は会話の id、orchestrating は統括の印のある会話か、ended は終了したか (終了した会話へは送れない) */
export type SpecTarget = { session: string; name: string; orchestrating: boolean; ended: boolean }

/**
 * スペックと QA の画面が、会話の仕組みに頼る所。画面の pages・components・lib は会話の口を直に使わず、これを通す。
 * Web チャットの実装は host/web-chat.tsx。会話の仕組みが無い環境では、既定 (noConversationHost) のまま動く
 */
export type SpecScreensHost = {
  /** そのスペックを進めている会話。居なければ null。agent は、作業用フォルダのスペックを開いているときの id */
  fetchTarget(project: string, spec: string, agent?: string, signal?: AbortSignal): Promise<SpecTarget | null>
  /** 会話へ送る関数を返すフック。送れたら true */
  useSend(target: SpecTarget | null): (text: string) => Promise<boolean>
  /** プロジェクトのどれかの会話が作業中か。作業が終わったときに QA を読み直す合図に使う */
  useWorking(project: string): boolean
  /** 会話を開くアドレス。会話の仕組みが無い環境は持たず、画面は会話の部品を出さない */
  conversationPath?(target: SpecTarget): string
  /** 作業用フォルダのブランチの名前 (表示用)。読めなければ null */
  fetchBranch?(agent: string, signal?: AbortSignal): Promise<string | null>
}

/** 会話の仕組みが無い環境の既定。記録だけができ、知らせる相手は居ない */
export const noConversationHost: SpecScreensHost = {
  fetchTarget: async () => null,
  useSend: () => async () => false,
  useWorking: () => false,
}

export const SpecScreensHostContext = createContext<SpecScreensHost>(noConversationHost)
export const useSpecScreensHost = () => useContext(SpecScreensHostContext)
