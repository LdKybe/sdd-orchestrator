"""kiro のプラグインのサーバー。plugin-host が /api/plugins/kiro の下に router を取り込む。

純粋なパッケージ kiro_spec(QA・スペック・実装の流れ・検査)を、サーバー・テスト・検査のコマンドが
同じ名前で読み込むため、このフォルダを読み込みの道に足す(読み込みの実体を 1 つにする)。
"""

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# 読み込みの道を足したあとに読む
from . import (  # noqa: E402 - 読み込みの道を足したあとに読む
    conversation,
    notices,
    owner_migration,
    retire,
    routes,
    spec_holders,  # noqa: F401 - 読み込みで書き込みの知らせに登録する
)
from .counts import (  # noqa: E402 - 読み込みの道を足したあとに読む
    sidebar_counts,  # noqa: F401 - 本体が、この名前で見つけて呼ぶ
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """起動の処理。本体の起動の処理(plugin-install の sync_safely)のあとに入る。
    担当の移し替えと古い写しの片づけは、ほかの kiro の処理より先に行う。どちらも起動を止めない。"""
    await asyncio.to_thread(owner_migration.run)
    await asyncio.to_thread(retire.run)
    watching = asyncio.create_task(notices.watch())
    try:
        yield
    finally:
        watching.cancel()
        await asyncio.gather(watching, return_exceptions=True)


router = APIRouter(lifespan=lifespan)
router.include_router(routes.router)
router.include_router(conversation.router)
