"""kiro のプラグインのテスト: 純粋なパッケージ kiro_spec を、サーバーと検査のコマンドと
同じ名前で読めるようにする。

本体のテストの差し替え(保存先を一時フォルダにする など)と、本体のテストの Lean の呼び出しの補助
(tests.lean_oracle)は、置き場の conftest.py(plugins/conftest.py)が読み込みの道に足す。
"""

import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


import pytest  # noqa: E402
from kiro_places import PLUGIN, REPO  # noqa: E402
from kiro_spec import files  # noqa: E402
from yaml_environment import MemoryLocks  # noqa: E402

from tests.conftest import use_plugin_files  # noqa: E402

# kiro_spec のファイル I/O の口を、本体の app.files と一緒に差し替える。読んでよいのは、kiro の
# フォルダと、kiro を配る一覧(marketplace.json)のフォルダ
use_plugin_files("kiro_spec.files", PLUGIN, REPO / ".claude-plugin")


@pytest.fixture(autouse=True)
def lock_polling(isolated_workspace):
    """本体のインメモリの実装に無い口 lock_polling を加える(実装は、試験ごとに新しい)。"""
    if not isinstance(files.FILES, files.OsFiles):
        files.FILES.lock_polling = MemoryLocks()


@pytest.fixture(autouse=True)
def read_link(isolated_workspace):
    """本体のインメモリの実装に無い口 read_link を加える。"""
    current = files.FILES
    if not isinstance(current, files.OsFiles):
        current.read_link = lambda link: str(current._find(link, follow_last=False)[1].target)


@pytest.fixture(autouse=True)
def reset_notices(isolated_workspace):
    """試験の後に、通知の予定を読み込んだ直後と同じに戻す。"""
    yield
    import importlib

    from app import plugin_host

    importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.notices").NOTICES.reset()


@pytest.fixture(autouse=True)
def spawn_listener(isolated_workspace):
    """起動の知らせの登録を、プラグインを読み込んだ直後と同じにする(本体の試験の後始末
    handoff_tools.reset() が、登録を空にするため)。"""
    import importlib

    from app import handoff_tools, plugin_host

    holders = importlib.import_module(f"{plugin_host.MODULE_PREFIX}.kiro.spec_holders")
    handoff_tools.reset()
    handoff_tools.on_spawn(holders.on_spawn)


def pytest_configure(config):
    # 本体の pyproject.toml と同じ登録。プラグインの試験のファイルだけを走らせるときにも効かせる
    config.addinivalue_line(
        "markers",
        "boundary: 本物のプロセス・ファイルの確定と錠・HTTP の口を通す試験",
    )
