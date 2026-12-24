"""プラグインのテストの置き場でも、ファイル I/O の口の切り替え(本体の conftest)が効くこと。"""

import pytest
from kiro_spec import files as kiro_files

from app import files as app_files
from tests.fakes.files import InMemoryFiles


def test_files_in_memory_puts_the_same_in_memory_files_in_both_modules(files_in_memory):
    assert isinstance(files_in_memory, InMemoryFiles)
    assert app_files.FILES is files_in_memory
    assert kiro_files.FILES is files_in_memory


def test_without_asking_both_modules_share_the_memory_files():
    assert isinstance(app_files.FILES, InMemoryFiles)
    assert kiro_files.FILES is app_files.FILES


@pytest.mark.boundary
def test_with_real_files_both_modules_are_real(real_files):
    assert isinstance(app_files.FILES, app_files.OsFiles)
    assert isinstance(kiro_files.FILES, kiro_files.OsFiles)
