"""QA の記録のファイルの確定(fsync)と錠(flock)を、ファイル I/O の口の本物の実装(kiro_spec.files の
OsFiles。app/plugins/conftest.py が本物の試験に real_files の目印を付ける)で動かす。

ふだんの試験は、確定と錠を偽物(fake_file_sync。何もしない確定と、パスごとのスレッドの錠)に
替える。ここでは本物のまま、確定した保存を別のプロセスが読めること、2 つのプロセスの保存が錠で
順に並ぶこと、錠を持つ間は保存と一覧の作り直しが待つことを確かめる。別のプロセスは本物の Python を
起こす(kiro_spec だけを読み、本体の app は読まない)。
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files, qa_yaml
from kiro_spec.qa_model import Answer, QuestionRecord
from kiro_spec.qa_store import FileQaStore

pytestmark = pytest.mark.boundary

INTERVIEW = "sample-feature"
BACKEND = Path(__file__).resolve().parents[1]

# 別のプロセスの台本の頭: 1 つの質問に回答を保存する記録を作る。
PREAMBLE = """
import fcntl, json, os, sys
from pathlib import Path
from kiro_spec import qa_store
from kiro_spec.qa_model import Answer

store = qa_store.FileQaStore(Path(sys.argv[1]))
question_id = sys.argv[2]
directory = store.directory("sample-feature")


def answered():
    current = store.get("sample-feature", question_id)
    update = {"status": "回答済", "answer": Answer(selected=["B"]), "version": current.version + 1}
    return current.model_copy(update=update), current.version


def probe():
    # 錠を取らずに試し、ほかの書き手が持っているかを知らせる(持たれていれば busy)。
    fd = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print("free", flush=True)
    except BlockingIOError:
        print("busy", flush=True)
    finally:
        os.close(fd)
"""

# ファイルの置き換え(os.replace)の前後を記録して保存する。pause なら、最初の置き換えの前で
# 止まって知らせ、標準入力に 1 行来るまで待つ(錠を持ったまま)。probe なら、保存の前に錠を試す。
WRITER = (
    PREAMBLE
    + """
log, mode = sys.argv[3], sys.argv[4]
original = os.replace
paused = []


def logged(source, target):
    if mode == "pause" and not paused:
        paused.append(True)
        print("paused", flush=True)
        sys.stdin.readline()
    with open(log, "a") as out:
        out.write(f"start {question_id}\\n")
    original(source, target)
    with open(log, "a") as out:
        out.write(f"end {question_id}\\n")


os.replace = logged
record, version = answered()
if mode == "probe":
    probe()
store.put(record, version)
"""
)

# 錠を試してから保存し、結果(ok か conflict)を出す。
PUT = (
    PREAMBLE
    + """
record, version = answered()
probe()
try:
    store.put(record, version)
    print("ok", flush=True)
except qa_store.VersionConflict:
    print("conflict", flush=True)
"""
)

# 錠を試してから一覧を作り直し、結果を出す。
REBUILD = (
    PREAMBLE
    + """
probe()
print(store.rebuild_index("sample-feature"), flush=True)
"""
)

# 質問と一覧の今の内容を出す。
READ = (
    PREAMBLE
    + """
record = store.get("sample-feature", question_id)
print(json.dumps({"version": record.version, "status": record.status,
                  "current": store.index_is_current("sample-feature")}))
"""
)


def python(code: str, *args: str, **kwargs: Any) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-c", code, *args], cwd=BACKEND, text=True, **kwargs)


def question_data(qid: str, **changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": qid,
        "interview": INTERVIEW,
        "title": f"{qid} の件名",
        "status": "未回答",
        "select": "1 つだけ",
        "background": "背景の文章。\n",
        "question": "どちらにしますか。",
        "why": "作り方が変わるためです。",
        "choices": [
            {"id": "A", "recommended": True, "text": "A にする。"},
            {"id": "B", "recommended": False, "text": "B にする。"},
        ],
        "recommendation": "A。",
        "answer": {"selected": [], "text": ""},
        "conclusion": "",
        "history": [],
        "version": 1,
    }
    data.update(changes)
    return data


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / ".kiro" / "specs" / INTERVIEW / "qa"
    folder.mkdir(parents=True)
    interview = {
        "interview": INTERVIEW,
        "purpose": "面談の目的。",
        "how_to_answer": "答え方。",
        "findings": [],
        "assumptions": [],
        "version": 1,
    }
    (folder / "interview.yaml").write_text(qa_yaml.dump(interview), "utf-8")
    for qid in ("Q-01", "Q-02"):
        (folder / f"{qid}.yaml").write_text(qa_yaml.dump(question_data(qid)), "utf-8")
    return tmp_path


def qa_dir(project: Path) -> Path:
    return project / ".kiro" / "specs" / INTERVIEW / "qa"


def answered(record: QuestionRecord) -> QuestionRecord:
    return record.model_copy(
        update={"status": "回答済", "answer": Answer(selected=["A"]), "version": 2}
    )


def test_confirmed_put_is_read_by_another_process(project: Path) -> None:
    store = FileQaStore(project)
    store.put(answered(store.get(INTERVIEW, "Q-01")), 1)
    reader = python(READ, str(project), "Q-01", stdout=subprocess.PIPE)
    out, _ = reader.communicate(timeout=60)
    assert reader.returncode == 0
    assert json.loads(out) == {"version": 2, "status": "回答済", "current": True}
    # 一時ファイルは残らない
    names = sorted(path.name for path in qa_dir(project).iterdir())
    assert names == ["Q-01.yaml", "Q-02.yaml", "index.yaml", "interview.yaml"]


def test_puts_from_two_processes_are_serialized(project: Path, tmp_path: Path) -> None:
    log = tmp_path / "replace.log"
    first = python(
        WRITER,
        str(project),
        "Q-01",
        str(log),
        "pause",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert first.stdin is not None and first.stdout is not None
    try:
        # 1 つ目は錠を持ったまま、質問の置き換えの前で止まっている
        assert first.stdout.readline() == "paused\n"
        second = python(WRITER, str(project), "Q-02", str(log), "probe", stdout=subprocess.PIPE)
        assert second.stdout is not None
        assert second.stdout.readline() == "busy\n"  # 錠はプロセスをまたいで効いている
        first.stdin.write("\n")
        first.stdin.flush()
        assert first.wait(timeout=60) == 0
        assert second.wait(timeout=60) == 0
    finally:
        first.kill()
        first.wait()
    owners = log.read_text("utf-8").split()[1::2]
    # 1 回の put は質問と一覧の 2 回の置き換え(start と end が 2 組)。ロックの中で続けて行うので、
    # 先のプロセスの 4 つの記録の間に、後のプロセスの記録は入らない。
    assert owners == ["Q-01"] * 4 + ["Q-02"] * 4
    store = FileQaStore(project)
    assert [store.get(INTERVIEW, qid).version for qid in ("Q-01", "Q-02")] == [2, 2]
    # 後から書いたプロセスの一覧の作り直しが、先の保存も含んでいる。
    assert store.index_is_current(INTERVIEW)
    index = qa_yaml.load((qa_dir(project) / "index.yaml").read_text("utf-8"))
    assert [entry["status"] for entry in index["questions"]] == ["回答済", "回答済"]


def test_put_waits_for_the_directory_lock(project: Path) -> None:
    store = FileQaStore(project)
    with files.lock(qa_dir(project)):
        writer = python(PUT, str(project), "Q-01", stdout=subprocess.PIPE)
        assert writer.stdout is not None
        assert writer.stdout.readline() == "busy\n"
        # 錠を持つ間に、ほかの書き手が版 2 を書く。待った保存は、錠の中で読み直して衝突になる
        (qa_dir(project) / "Q-01.yaml").write_text(
            qa_yaml.dump(question_data("Q-01", title="先に書いた", version=2)), "utf-8"
        )
    out, _ = writer.communicate(timeout=60)
    assert writer.returncode == 0
    assert out == "conflict\n"
    assert store.get(INTERVIEW, "Q-01").title == "先に書いた"


def test_rebuild_index_waits_for_the_directory_lock(project: Path) -> None:
    store = FileQaStore(project)
    with files.lock(qa_dir(project)):
        rebuilder = python(REBUILD, str(project), "Q-01", stdout=subprocess.PIPE)
        assert rebuilder.stdout is not None
        assert rebuilder.stdout.readline() == "busy\n"
        # 錠を持つ間に質問を書き換える。待った作り直しは、書き換えた後の質問から一覧を作る
        (qa_dir(project) / "Q-02.yaml").write_text(
            qa_yaml.dump(question_data("Q-02", title="直した件名", version=2)), "utf-8"
        )
    out, _ = rebuilder.communicate(timeout=60)
    assert rebuilder.returncode == 0
    assert out == "written\n"
    assert store.index_is_current(INTERVIEW)
    index = qa_yaml.load((qa_dir(project) / "index.yaml").read_text("utf-8"))
    assert [entry["title"] for entry in index["questions"]] == ["Q-01 の件名", "直した件名"]
