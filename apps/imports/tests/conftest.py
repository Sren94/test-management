import pytest

from .samples import make_workbook


@pytest.fixture
def make_book(tmp_path):
    """make_book({"Sheet": [[...], ...]}, hidden=(...), merges={"Sheet": ["B4:B6"]})
    -> path of a real .xlsx file."""

    def _make(sheets, hidden=(), merges=None, name="book.xlsx"):
        return make_workbook(tmp_path / name, sheets, hidden, merges)

    return _make


@pytest.fixture
def open_sheet(make_book):
    """open_sheet(rows) -> (workbook, first sheet): the common case in header tests."""
    from apps.imports import excel

    def _open(rows, title="Hoja"):
        workbook = excel.open_workbook(make_book({title: rows}))
        return workbook, workbook[title]

    return _open