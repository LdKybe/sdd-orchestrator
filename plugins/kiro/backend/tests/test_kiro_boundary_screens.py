"""スペックの画面の記録を、Web チャットの本体なしで、本物のファイルの確定と錠で書いて読む。

別のプロセスの Python が kiro_spec だけを読み込み(本体の app は、読み込もうとすると失敗する)、
要件の承認・修正の依頼・アーカイブを書く。書いた物を、このプロセスで読む。ふだんの試験は、確定と錠を
偽物(fake_file_sync)に替える。
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from kiro_spec import qa_yaml
from kiro_spec.screens import FolderHost, ScreenService
from screen_project import APPROVED, NOW_TEXT, PROJECT, Folder, now, spec_json

pytestmark = pytest.mark.boundary

BACKEND = Path(__file__).resolve().parents[1]

# 本体を読み込めないようにしてから、kiro_spec の全部の部品を読み込み、3 つのスペックに書く
WRITER = """
import importlib, pkgutil, sys
sys.modules["app"] = None
import kiro_spec
for module in pkgutil.walk_packages(kiro_spec.__path__, "kiro_spec."):
    importlib.import_module(module.name)

from datetime import UTC, datetime
from pathlib import Path
from kiro_spec.screens import FolderHost, ScreenService

root = Path(sys.argv[1])
service = ScreenService(FolderHost(root), lambda: datetime(2026, 12, 22, 9, 0, tzinfo=UTC))
rev = service.spec_detail(root.name, "cart")["requirements_rev"]
service.approve(root.name, "cart", rev)
service.request_revision(root.name, "stock", rev, "直す。")
service.set_archived(root.name, "old", True)
"""


def test_records_are_written_without_the_app(tmp_path: Path) -> None:
    folder = Folder(tmp_path / PROJECT)
    for name in ("cart", "stock", "old"):
        folder.spec(name)
    before = folder.files()

    command = [sys.executable, "-c", WRITER, str(folder.root)]
    done = subprocess.run(command, cwd=BACKEND, capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stderr) == (0, "")

    assert folder.read_json("cart")["approvals"] == APPROVED
    assert folder.read_json("old") == {**spec_json(), "archived_at": NOW_TEXT}
    request = ".kiro/specs/stock/revisions/RR-01.yaml"
    assert qa_yaml.load((folder.root / request).read_text("utf-8"))["text"] == "直す。\n"
    # 新しいファイルは依頼の 1 つだけで、一時ファイルは残らない
    assert folder.files().keys() - before.keys() == {request}
    assert folder.read_json("stock") == json.loads(before[".kiro/specs/stock/spec.json"])
    service = ScreenService(FolderHost(folder.root), now)
    waits = {row["name"]: row["waits"]["approval"] for row in service.spec_rows(PROJECT)}
    assert waits == {"cart": False, "stock": False, "old": False}
