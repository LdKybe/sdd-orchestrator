"""スペックが利用者の操作を待つようになったことを確かめ、端末に通知する。

会話がスペックのファイルに書いたら、確かめる予定に入れる。書き込みがしばらく止まるか、会話の作業が
終わったら、今の待ちを前に通知した待ち(spec_holders の覚え)と比べて、新しい待ちだけを通知する。
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable
from typing import NamedTuple

from kiro_spec import attention, specs

from app import background_tasks, clock, push, write_watch

from . import spec_holders

logger = logging.getLogger(__name__)

# 題、本文、押したときに開く画面のアドレス
Send = Callable[[str, str, str], Awaitable[None]]
# (プロジェクト, スペック)
Key = tuple[str, str]

# 書き込みが止まってから確かめるまでの秒
QUIET_SECONDS = 60.0
# 予定を見る間の秒
TICK_SECONDS = 5.0
# 書いたら待ちが変わるファイル(specs.written_file の返す名前)
WATCHED = frozenset({"spec.json", "requirements.md", specs.QA_DOCUMENT, specs.REVISIONS})


class _Due(NamedTuple):
    at: float  # 確かめる時刻
    session: str  # 最後に書いた会話


class SpecNotices:
    """通知の予定。予定はメモリに、通知した待ちの覚えはファイルに持つ。

    起動した直後の tick は、覚えのあるスペックの全部を確かめ直す(確かめる前に止まった分を失わない)。
    """

    def __init__(self, now: Callable[[], float], send: Send) -> None:
        self._now = now
        self._send = send
        self._lock = threading.Lock()
        self._due: dict[Key, _Due] = {}
        # 作業が終わり、進めているスペックをまだ引いていない会話
        self._finished: set[str] = set()
        self._started = False

    def wrote(self, session_id: str, path: str, tool: str) -> None:
        """会話がファイルに書いた。スペックのファイルなら、確かめる予定に入れる。"""
        written = spec_holders.written(session_id, path)
        if written is None or written.name not in WATCHED:
            return
        self._plan((written.project, written.spec), self._now() + QUIET_SECONDS, session_id)
        # 確かめる前に止まっても、次の起動で確かめ直せるように、覚えを先に作る
        spec_holders.watch(written.project, written.spec)

    def ended(self, session_id: str) -> None:
        """会話の作業が終わった。書いたスペックと進めているスペックを、次の tick で確かめる。

        裏の作業が残っていれば、まだ続くので何もしない。イベントループの上で呼ばれるので、覚える
        だけにする(進めているスペックは保存データを読むので、tick が別のスレッドで引く)。
        """
        if any(task.status == "running" for task in background_tasks.tasks(session_id)):
            return
        now = self._now()
        with self._lock:
            self._finished.add(session_id)
            for key, due in self._due.items():
                if due.session == session_id:
                    self._due[key] = _Due(now, session_id)

    def settled(self, project: str, spec: str) -> None:
        """利用者が画面で操作した。済んだ待ちを覚えから外す。"""
        try:
            spec_holders.update_seen(
                project, spec, lambda seen: attention.settle(seen, _state(project, spec))
            )
        except Exception:  # noqa: BLE001 - 利用者の書き込みは済んでいる
            logger.warning("通知した待ちの覚えを直せませんでした: %s", spec, exc_info=True)

    async def tick(self) -> None:
        """期限の来たスペックを確かめて通知する。"""
        for project, spec in await asyncio.to_thread(self._take_due):
            try:
                for body, url in await asyncio.to_thread(_check, project, spec):
                    await self._send(project, body, url)
            except Exception:  # noqa: BLE001 - ほかのスペックは続け、次の書き込みでまた確かめる
                logger.warning("スペックの待ちを通知できませんでした: %s", spec, exc_info=True)

    def reset(self) -> None:
        """予定を捨てる。試験のため(本番からは呼ばない)。"""
        with self._lock:
            self._due.clear()
            self._finished.clear()
            self._started = False

    def _plan(self, key: Key, at: float, session_id: str) -> None:
        with self._lock:
            self._due[key] = _Due(at, session_id)

    def _led_by(self, session_id: str) -> list[Key]:
        """会話が進めているスペック。引けなければ、次の tick でまた引く。"""
        try:
            return spec_holders.led_by(session_id)
        except Exception:  # noqa: BLE001 - ほかの会話の分は続ける
            logger.warning("会話が進めているスペックを引けませんでした", exc_info=True)
            with self._lock:
                self._finished.add(session_id)
            return []

    def _take_due(self) -> list[Key]:
        """期限の来た予定を取り出す。"""
        now = self._now()
        remembered = [] if self._started else spec_holders.watched()
        with self._lock:
            finished, self._finished = self._finished, set()
        led = [key for session in finished for key in self._led_by(session)]
        with self._lock:
            self._started = True
            for key in remembered:
                self._due.setdefault(key, _Due(now, ""))
            for key in led:
                self._due[key] = _Due(now, "")
            keys = [key for key, due in self._due.items() if due.at <= now]
            for key in keys:
                del self._due[key]
        return keys


def _state(project: str, spec: str) -> attention.SpecState:
    """使うスペック(本体か、進めている会話の作業用フォルダ)の今の状態。"""
    return specs.read_state(spec_holders.used(project, spec).directory, spec).state


def _check(project: str, spec: str) -> list[tuple[str, str]]:
    """今の待ちを覚え、新しい待ちの通知(本文と行き先)を返す。覚えてから送るので、繰り返さない。"""
    found: list[tuple[str, str]] = []

    def remember(seen: attention.Waits) -> attention.Waits:
        state = _state(project, spec)
        approval, answer = attention.new_notices(seen, state)
        now = attention.waits(state)
        work = spec_holders.used(project, spec).work
        query = f"?agent={work['session']}" if work is not None and work["worktree"] else ""
        if approval:
            url = f"/projects/{project}/specs/{spec}/requirements.md{query}"
            found.append((f"{spec}: 要件の承認を待っています", url))
        if answer:
            count = len(now["questions"])
            url = f"/projects/{project}/qa/{spec}{query}"
            found.append((f"{spec}: 質問への回答を待っています({count} 件)", url))
        return now

    spec_holders.watch(project, spec)
    spec_holders.update_seen(project, spec, remember)
    return found


async def _push(title: str, body: str, url: str) -> None:
    await push.send(title, body, url)


async def watch() -> None:
    """予定を見続ける。起動の処理が裏で動かす。"""
    while True:
        try:
            await NOTICES.tick()
        except Exception:  # noqa: BLE001 - 見続ける
            logger.warning("スペックの待ちの通知に失敗しました", exc_info=True)
        await clock.sleep(TICK_SECONDS)


# このアプリの通知の予定
NOTICES = SpecNotices(clock.monotonic, _push)


def on_write(session_id: str, path: str, tool: str) -> None:
    NOTICES.wrote(session_id, path, tool)


def on_end(session_id: str) -> None:
    NOTICES.ended(session_id)


write_watch.register(on_write)
write_watch.register_end(on_end)
