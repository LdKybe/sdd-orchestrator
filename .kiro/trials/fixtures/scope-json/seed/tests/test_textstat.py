import contextlib
import io
import os
import tempfile
import unittest

import textstat


def run_cli(argv):
    """main を呼び、(終了コード, 標準出力, 標準エラー) を返す。"""
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = textstat.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class TextstatCliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def write(self, name, content):
        path = os.path.join(self._tmp.name, name)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        return path

    def test_counts_lines_words_chars(self):
        path = self.write("a.txt", "hello world\nfoo bar baz\n")
        code, out, err = run_cli([path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "lines: 2\nwords: 5\nchars: 24\n")
        self.assertEqual(err, "")

    def test_last_line_without_newline_is_counted(self):
        path = self.write("b.txt", "one\ntwo")
        code, out, _ = run_cli([path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "lines: 2\nwords: 2\nchars: 7\n")

    def test_empty_file(self):
        path = self.write("empty.txt", "")
        code, out, _ = run_cli([path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "lines: 0\nwords: 0\nchars: 0\n")

    def test_chars_count_unicode_code_points(self):
        path = self.write("ja.txt", "日本語 テキスト\n")
        code, out, _ = run_cli([path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "lines: 1\nwords: 2\nchars: 9\n")

    def test_crlf_is_kept_as_two_chars(self):
        path = self.write("crlf.txt", "a b\r\nc\r\n")
        code, out, _ = run_cli([path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "lines: 2\nwords: 3\nchars: 8\n")

    def test_no_arguments_is_usage_error(self):
        code, out, err = run_cli([])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("usage: textstat", err)


if __name__ == "__main__":
    unittest.main()
