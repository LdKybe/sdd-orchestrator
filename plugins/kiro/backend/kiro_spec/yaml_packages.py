"""YAML を読み書きするパッケージ(ruamel.yaml と、C で書かれた読み取り ruamel.yaml.clib)を用意する。

qa_yaml が、初めて YAML を読み書きするときに `ensure` を呼ぶ。サーバーのコードを読み込むときには
呼ばない。kiro がインストールする物の置き場 `tools_dir` と、プロセスの起動 `run_to_end` は、
lean_install も使う。
"""

import hashlib
import importlib
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from kiro_spec import files
from kiro_spec.processes import kill_tree

# 決まった秒数までコマンドを走らせ、出力を文字列で返す: run(command, timeout=秒, env=環境変数)
Run = Callable[..., subprocess.CompletedProcess[str]]

NAMES = "ruamel.yaml と ruamel.yaml.clib"
# インストールするパッケージの版と、配布物のハッシュ
REQUIREMENTS = Path(__file__).with_name("yaml-requirements.txt")
INSTALL_SECONDS = 15
# ほかのインストールを待つ上限。1 回のインストールの、2 つのコマンドの打ち切りの時間の合計
WAIT_SECONDS = 2 * INSTALL_SECONDS
# ロックを取り直す間隔
POLL_SECONDS = 0.2
# ロックを待つときの時計と休み(試験は、待たずに時刻だけを進める物に替える)
clock = time.monotonic
sleep = time.sleep
# 失敗の理由に載せる、コマンドの出力の長さ(終わりの方を残す)
MAX_REASON_CHARS = 500
# インストールした場所(引数)だけを加えた Python で走らせる。C で書かれた読み取りが無いと、
# ruamel.yaml は黙って遅い Python の読み取りで動くので、両方を読み込む
CHECK = """\
import sys
sys.path.insert(0, sys.argv[1])
import ruamel.yaml
from _ruamel_yaml import CParser
"""


class PackagesUnavailable(Exception):
    """パッケージを用意できない理由。用意できなかった物の名前を含む、利用者に見せる日本語の文。"""

    def __init__(self, reason: str):
        super().__init__(f"YAML のパッケージ({NAMES})をインストールできませんでした: {reason}")


class CommandFailed(Exception):
    """インストールのコマンドが失敗した理由。"""


def tools_dir() -> Path:
    """kiro だけが使う物のインストール先。コンテナを作り直しても残る。"""
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "kiro" / "tools"


def run_to_end(
    command: Sequence[str],
    *,
    timeout: float,
    env: Mapping[str, str] | None = None,
    pass_fds: Sequence[int] = (),
) -> subprocess.CompletedProcess[str]:
    """コマンドを走らせる。時間を過ぎたら、コマンドが起動した子のプロセスも一緒に止める。

    pass_fds は、コマンドに引き継がせる、開いたファイルの番号。
    """
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
        pass_fds=pass_fds,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except BaseException:
            kill_tree(process)
            raise
        code = process.returncode
        # 見逃しを数えない理由: 呼び側は、結果に入れたコマンドを読まない
        return subprocess.CompletedProcess(
            command, code, stdout, stderr
        )  # pragma: no mutate: 上の理由


@contextmanager
def install_lock(folder: Path, run: Run, *, name: str, limit: float) -> Iterator[Run]:
    """folder のロックを取り、ロックを引き継がせてコマンドを走らせる `run` を渡す。

    自分だけが止められると、起動したコマンドは残って、一時フォルダに書き続けることがある。ロックは
    そのコマンドが終わるまで外れないので、次のインストールが同じ場所に同時に書くことは無い。

    ロックをすぐに取れなければ、name のために待っていることを 1 回だけ知らせる。limit 秒を過ぎたら、
    待つのをやめて CommandFailed。ロックを持っているプロセスは止めない。
    """
    with files.lock_polling(folder, _waiter(folder, name, limit)) as held:
        yield run if held is None else partial(run, pass_fds=(held,))


def _waiter(folder: Path, name: str, limit: float) -> Callable[[], None]:
    """ロックを取れないたびに呼ぶ関数。少し休む。上限を過ぎたら CommandFailed。"""
    deadline: float | None = None

    def wait() -> None:
        nonlocal deadline
        if deadline is None:
            deadline = clock() + limit
            print(
                f"ほかのインストールが終わるのを待っています({name} のため。最長 {limit} 秒)",
                file=sys.stderr,
            )
        elif clock() >= deadline:
            raise CommandFailed(
                f"ほかのインストールが {limit} 秒以内に終わりませんでした。"
                f"{folder} をロックしているインストールのプロセスを確かめ、"
                "終わらせてから、やり直してください"
            )
        sleep(POLL_SECONDS)

    return wait


def succeed(
    run: Run, command: Sequence[str], *, timeout: float, env: Mapping[str, str] | None = None
) -> str:
    """コマンドを走らせ、標準出力を返す。失敗したら CommandFailed。"""
    try:
        done = run(command, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as error:
        raise CommandFailed(f"{command[0]} が {timeout} 秒以内に終わりませんでした") from error
    if done.returncode != 0:
        raise CommandFailed(" ".join(done.stderr.split())[-MAX_REASON_CHARS:])
    return done.stdout


def ensure(*, run: Run = run_to_end) -> None:
    """ruamel.yaml を読み込めるようにする。用意できなければ PackagesUnavailable。

    失敗したことは覚えない。次に使うときに、もう一度インストールする。
    """
    if _loads():
        return
    digest = hashlib.sha256(files.read_bytes(REQUIREMENTS)).hexdigest()[:12]
    parent = tools_dir() / "python"
    folder = parent / f"{sys.version_info.major}.{sys.version_info.minor}-{digest}"
    try:
        files.make_dir(parent)
        # ほかのスレッドやプロセスがインストールしている間は待ち、そのあとで、もう一度探す
        name = f"YAML のパッケージ({NAMES})"
        with install_lock(parent, run, name=name, limit=WAIT_SECONDS) as locked_run:
            if not _loads_from(folder):
                _install(folder, locked_run)
                if not _loads_from(folder):
                    raise PackagesUnavailable("インストールした物を読み込めません")
    except (OSError, CommandFailed) as error:
        raise PackagesUnavailable(str(error)) from error


def _loads() -> bool:
    try:
        importlib.import_module("ruamel.yaml")
    except ImportError:
        return False
    return True


def _loads_from(folder: Path) -> bool:
    """folder を読み込む場所の先頭に加えて、読み込めるか。読み込めなければ、場所を元に戻す。"""
    sys.path.insert(0, str(folder))
    importlib.invalidate_caches()
    if _loads():
        return True
    sys.path.remove(str(folder))
    return False


def _install(folder: Path, run: Run) -> None:
    """一時フォルダに入れ、読み込めることを確かめてから、folder に名前を変える。"""
    print(f"YAML のパッケージ({NAMES})を {folder} にインストールします", file=sys.stderr)
    stage = folder.with_name(f".{folder.name}.part")
    # 読み込めない物と、途中で止まったプロセスの残り
    files.remove_tree(folder)
    files.remove_tree(stage)
    options = ["--quiet", "--no-deps", "--only-binary", ":all:", "--require-hashes"]
    places = ["--python", sys.executable, "--target", str(stage)]
    command = ["uv", "pip", "install", *options, *places, "--requirements", str(REQUIREMENTS)]
    try:
        succeed(run, command, timeout=INSTALL_SECONDS)
        succeed(run, [sys.executable, "-I", "-c", CHECK, str(stage)], timeout=INSTALL_SECONDS)
        files.rename(stage, folder)
    finally:
        files.remove_tree(stage)
    print(f"YAML のパッケージ({NAMES})をインストールしました", file=sys.stderr)
