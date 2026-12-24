"""kiro_spec のファイル I/O の口の本物の実装が、本体の `app.files` と同じ約束を守ること。

確かめの関数は本体の tests/files_contract.py にあり、本体の試験(tests/boundary/test_files.py)と
同じ物を流す。品質の確かめは、kiro_spec のコードをこの置き場の試験だけで確かめるので、ここにも要る。
"""

from pathlib import Path

import pytest
from kiro_spec import files

from tests import files_contract

pytestmark = pytest.mark.boundary


@pytest.fixture
def subject(tmp_path, monkeypatch) -> files_contract.Subject:
    fs = files.OsFiles()
    monkeypatch.setattr(files, "FILES", fs)

    def failing(fd: int, path: Path) -> None:
        raise OSError("確定できない")

    def fail_sync() -> None:
        fs.sync = failing

    return files_contract.Subject(
        fs=fs,
        module=files,
        root=tmp_path / "root",
        fail_sync=fail_sync,
        chdir=monkeypatch.chdir,
    )


@pytest.mark.parametrize(
    "check", files_contract.PORTABLE + files_contract.OS_ONLY, ids=lambda f: f.__name__
)
def test_real_files_keep_the_contract(subject, check):
    check(subject)
