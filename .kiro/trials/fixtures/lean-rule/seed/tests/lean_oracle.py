"""テストから Lean のモデルを動かす部品(unittest 用)。

モデルの実行ファイル(`lake` の名前は `<モデル>_oracle`)をビルドして起動し、1 行に 1 つの JSON で
やり取りする。やり取りの形は lean/OracleLib.lean の説明のとおり。

動かせないとき(lake が無い、ビルドに失敗した、実行ファイルが途中で終わった・返事をしない、
error が返った)は、どれも理由つきの LeanOracleError(AssertionError)で失敗させる。
テストを飛ばす(skip)ことはしない: 飛ばすと、差分テストが消えたことに誰も気づかない。

使い方(テストのファイルで):

    class TestX(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.oracle = LeanOracle("my_model")   # クラスで 1 回だけ起動する

        @classmethod
        def tearDownClass(cls):
            cls.oracle.close()

        def test_x(self):
            self.oracle.reset()
            reply = self.oracle.call("op_name", value=1)
"""

import json
import os
import selectors
import shutil
import subprocess
import tempfile
from pathlib import Path

LEAN_DIR = Path(__file__).resolve().parents[1] / "lean"


class LeanOracleError(AssertionError):
    """モデルを動かせなかった、またはモデルが error を返した。テストの失敗として扱う。"""


def _check_ints(value, path):
    if isinstance(value, float):
        raise LeanOracleError(f"{path} が小数です。モデルとのやり取りでは整数だけを使います")
    if isinstance(value, dict):
        for k, v in value.items():
            _check_ints(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _check_ints(v, f"{path}[{i}]")


class LeanOracle:
    """1 つのモデルの実行ファイル。`call` で 1 行送って 1 行受け取り、`reset` で状態を戻す。"""

    def __init__(self, model, lean_dir=LEAN_DIR, timeout=60.0, build_timeout=1800.0):
        self.model = model
        self.timeout = timeout
        self._broken = None
        exe_name = f"{model}_oracle"
        lake = shutil.which("lake")
        if lake is None:
            raise LeanOracleError("lake が見つかりません。Lean の入った開発コンテナで走らせてください")
        try:
            build = subprocess.run(
                [lake, "build", exe_name], cwd=lean_dir, capture_output=True, text=True, timeout=build_timeout
            )
        except subprocess.TimeoutExpired:
            raise LeanOracleError(f"モデル {model} のビルドが {build_timeout} 秒で終わりません") from None
        if build.returncode != 0:
            raise LeanOracleError(
                f"モデル {model} のビルドに失敗しました(lake build {exe_name}、終了コード {build.returncode}):\n"
                f"{build.stdout}{build.stderr}"
            )
        exe = Path(lean_dir) / ".lake" / "build" / "bin" / exe_name
        if not exe.is_file():
            raise LeanOracleError(f"ビルドのあとに実行ファイル {exe} がありません")
        self._stderr = tempfile.TemporaryFile()
        self._proc = subprocess.Popen(
            [str(exe)], cwd=lean_dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr
        )
        self._selector = selectors.DefaultSelector()
        self._selector.register(self._proc.stdout, selectors.EVENT_READ)
        self._buffer = b""

    def _stderr_text(self):
        self._stderr.seek(0)
        return self._stderr.read().decode(errors="replace").strip()

    def _stop(self):
        if self._proc.poll() is None:
            self._proc.kill()
        self._proc.wait()

    def _ended(self, line):
        try:
            code = self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._stop()
            code = "不明。止めました"
        self._broken = "実行ファイルが途中で終わりました"
        return LeanOracleError(
            f"モデル {self.model} の実行ファイルが途中で終わりました(終了コード {code})。"
            f"送った行: {line}\n{self._stderr_text()}"
        )

    def _read_line(self, line):
        fd = self._proc.stdout.fileno()
        while b"\n" not in self._buffer:
            if not self._selector.select(self.timeout):
                self._stop()
                self._broken = f"返事が {self.timeout} 秒の時間切れになりました"
                raise LeanOracleError(f"モデル {self.model} の実行ファイルが返事をしません。送った行: {line}")
            chunk = os.read(fd, 65536)
            if not chunk:
                raise self._ended(line)
            self._buffer += chunk
        reply, _, self._buffer = self._buffer.partition(b"\n")
        return reply

    def _send(self, message):
        if self._broken is not None:
            raise LeanOracleError(f"モデル {self.model} とのやり取りを続けられません(前の呼び出しで、{self._broken})")
        _check_ints(message, "入力")
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        try:
            self._proc.stdin.write(line.encode() + b"\n")
            self._proc.stdin.flush()
        except BrokenPipeError:
            raise self._ended(line) from None
        raw = self._read_line(line)
        try:
            reply = json.loads(raw)
        except json.JSONDecodeError:
            raise LeanOracleError(f"モデル {self.model} の返事を JSON として読めません: {raw!r}") from None
        if not isinstance(reply, dict):
            raise LeanOracleError(f"モデル {self.model} の返事がオブジェクトではありません: {raw!r}")
        if "error" in reply:
            raise LeanOracleError(f"モデル {self.model} が error を返しました: {reply['error']}(送った行: {line})")
        return reply

    def call(self, op, **fields):
        """操作 `op` を 1 行送り、返事の 1 行を返す。"""
        return self._send({"op": op, **fields})

    def reset(self):
        """モデルの状態を最初に戻す。"""
        reply = self._send({"op": "reset"})
        if reply != {"ok": True}:
            raise LeanOracleError(f"モデル {self.model} の reset の返事が違います: {reply}")

    def close(self):
        if self._proc.poll() is None:
            try:
                self._proc.stdin.close()
                self._proc.wait(timeout=2)
            except (BrokenPipeError, subprocess.TimeoutExpired):
                self._proc.kill()
                self._proc.wait()
        self._selector.close()
        self._stderr.close()
