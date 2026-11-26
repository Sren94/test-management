import json
from datetime import date, datetime

import pytest

from apps.imports import excel
from apps.imports.excel import ExcelImportError, clean_value

from .samples import MATRIX_HEADERS, matrix_row

SHEET = "ESCENARIOS"
TITLE_ROWS = [["", "", "F-00.04.0A.04.01-003 - 649266 ACTUALIZACION"], []]  # headers on row 3

FULL = {
    "id": 1,
    "block": "SVA",
    "scenario": "Activación",
    "complexity": "Media (Medium)",
    "case_name": "Cliente nuevo Pospago realiza una activación con oferta primaria",
    "case_type": "TestToPass",
    "expected_result": "Validar que se visualicen los datos:\ncódigo: AM30P\nrenta: $111.20",
    "preconditions": "1. Usuario CAC\n2. Oferta primaria activa",
    "comment": "La prueba termina hasta validar factura",
    "region": "R9",
}


def extract(make_book, rows, **kwargs):
    """Builds a workbook like the real one (title rows, headers on row 3, cases from row 4)."""
    path = make_book({SHEET: [*TITLE_ROWS, MATRIX_HEADERS, *rows]}, **kwargs)
    return excel.extract_matrix(path, SHEET)


# --- values ---------------------------------------------------------------------
def test_clean_value_turns_every_kind_of_cell_into_clean_text():
    cases = [
        (None, ""),
        (0, "0"),
        (1, "1"),
        (1.0, "1"),
        (1.5, "1.5"),
        (649266.0, "649266"),
        ("  hola  ", "hola"),
        ("   ", ""),
        ("a\r\nb", "a\nb"),
        ("a\rb", "a\nb"),
        (datetime(2026, 11, 21), "2026-11-21"),
        (datetime(2026, 11, 21, 13, 30), "2026-11-21 13:30"),
        (date(2026, 11, 21), "2026-11-21"),
        (True, "Sí"),
        (False, "No"),
    ]
    for raw, expected in cases:
        assert clean_value(raw) == expected, raw


# --- one case -------------------------------------------------------------------
def test_a_case_gets_its_ten_fields(make_book):
    result = extract(make_book, [matrix_row(**FULL)])
    assert result.sheet == SHEET
    assert result.header_row == 3
    assert len(result.cases) == 1
    case = result.cases[0]
    assert case.row == 4
    assert case.data == {**FULL, "id": "1"}
    assert result.warnings == []


def test_the_extra_column_is_ignored(make_book):
    result = extract(make_book, [matrix_row(**FULL, adjustment="Pedro")])
    assert set(result.cases[0].data) == {
        "id", "block", "scenario", "complexity", "case_name", "case_type",
        "expected_result", "preconditions", "comment", "region",
    }


def test_empty_cells_are_empty_text(make_book):
    result = extract(make_book, [matrix_row(**{**FULL, "comment": None, "preconditions": None})])
    data = result.cases[0].data
    assert data["comment"] == ""
    assert data["preconditions"] == ""


def test_multi_line_text_keeps_its_line_breaks(make_book):
    text = "1. Usuario CAC\n2. Oferta primaria\n3. Oferta suplementaria"
    result = extract(make_book, [matrix_row(**{**FULL, "preconditions": text})])
    assert result.cases[0].data["preconditions"] == text


def test_ids_can_be_numbers_decimals_or_text(make_book):
    rows = [
        matrix_row(**{**FULL, "id": value, "case_name": f"Caso {index}"})
        for index, value in enumerate([1, 2.0, "TC-03"])
    ]
    result = extract(make_book, rows)
    assert [case.data["id"] for case in result.cases] == ["1", "2", "TC-03"]


def test_dates_and_numbers_come_out_as_clean_text(make_book):
    row = matrix_row(**{**FULL, "comment": datetime(2026, 11, 21), "complexity": 3.0, "region": 9})
    data = extract(make_book, [row]).cases[0].data
    assert data["comment"] == "2026-11-21"
    assert data["complexity"] == "3"
    assert data["region"] == "9"


# --- several cases and empty rows -----------------------------------------------
def test_cases_keep_their_order_and_excel_rows(make_book):
    rows = [matrix_row(**{**FULL, "id": n, "case_name": f"Caso {n}"}) for n in (1, 2, 3)]
    result = extract(make_book, rows)
    assert [(case.row, case.data["id"], case.data["case_name"]) for case in result.cases] == [
        (4, "1", "Caso 1"),
        (5, "2", "Caso 2"),
        (6, "3", "Caso 3"),
    ]


def test_blank_rows_between_cases_are_skipped(make_book):
    rows = [matrix_row(**FULL), [], [], matrix_row(**{**FULL, "id": 2, "case_name": "Otro"})]
    result = extract(make_book, rows)
    assert [case.row for case in result.cases] == [4, 7]
    assert result.warnings == []


def test_reading_stops_after_a_long_run_of_blank_rows(make_book):
    far = matrix_row(**{**FULL, "id": 2, "case_name": "Lejano"})
    rows = [matrix_row(**FULL)] + [[] for _ in range(excel.MAX_BLANK_ROWS + 5)] + [far]
    result = extract(make_book, rows)
    assert [case.data["case_name"] for case in result.cases] == [FULL["case_name"]]


# --- rows that are not usable ---------------------------------------------------
def test_a_row_without_a_case_name_is_skipped_with_a_warning(make_book):
    rows = [
        matrix_row(**FULL),
        matrix_row(id=2, scenario="Huérfano"),
        matrix_row(**{**FULL, "id": 3, "case_name": "Tres"}),
    ]
    result = extract(make_book, rows)
    assert [case.data["id"] for case in result.cases] == ["1", "3"]
    assert len(result.warnings) == 1
    assert "fila 5" in result.warnings[0]
    assert "NO. 2" in result.warnings[0]


def test_a_row_with_only_the_extra_column_is_skipped(make_book):
    result = extract(make_book, [matrix_row(**FULL), matrix_row(adjustment="nota suelta")])
    assert len(result.cases) == 1
    assert "fila 5" in result.warnings[0]


def test_a_case_without_an_id_is_kept_with_a_warning(make_book):
    result = extract(make_book, [matrix_row(**{**FULL, "id": None})])
    assert len(result.cases) == 1
    assert result.cases[0].data["id"] == ""
    assert len(result.warnings) == 1
    assert "no tiene NO." in result.warnings[0]


def test_a_repeated_id_is_reported_with_its_rows(make_book):
    rows = [matrix_row(**FULL), matrix_row(**{**FULL, "case_name": "Otro"})]  # both are NO. 1
    result = extract(make_book, rows)
    assert len(result.cases) == 2
    assert result.warnings == ["Matriz: el NO. '1' está repetido (filas 4, 5)."]


# --- merged cells ---------------------------------------------------------------
def test_merged_cells_repeat_their_value_down_the_range(make_book):
    rows = [
        matrix_row(
            **{
                **FULL,
                "id": n,
                "case_name": f"Caso {n}",
                "block": "SVA" if n == 1 else None,
                "region": "R9" if n == 1 else None,
            }
        )
        for n in (1, 2, 3)
    ]
    result = extract(make_book, rows, merges={SHEET: ["B4:B6", "J4:J6"]})
    assert [case.data["block"] for case in result.cases] == ["SVA", "SVA", "SVA"]
    assert [case.data["region"] for case in result.cases] == ["R9", "R9", "R9"]


def test_a_merged_range_over_empty_rows_does_not_create_cases(make_book):
    rows = [matrix_row(**FULL), matrix_row(**{**FULL, "id": 2, "case_name": "Dos", "block": None})]
    result = extract(make_book, rows, merges={SHEET: ["B4:B8"]})  # rows 6 to 8 are empty
    assert len(result.cases) == 2
    assert result.cases[1].data["block"] == "SVA"
    assert result.warnings == []


# --- headers --------------------------------------------------------------------
def test_columns_in_any_order(make_book):
    by_header = {
        "NO.": 1,
        "Vertical/Dominio": "SVA",
        "Escenario": "Activación",
        "Complejidad": "Media",
        "Nombre del caso de Prueba": "Caso",
        "Tipo de Caso de Prueba": "TestToPass",
        "Resultado Esperado": "Ok",
        "Precondiciones": "Pre",
        "Comentario": "Nota",
        "Región": "R9",
    }
    headers = list(reversed(by_header))
    path = make_book({SHEET: [headers, [by_header[header] for header in headers]]})
    result = excel.extract_matrix(path, SHEET)
    assert result.header_row == 1
    assert result.cases[0].data == {
        "id": "1",
        "block": "SVA",
        "scenario": "Activación",
        "complexity": "Media",
        "case_name": "Caso",
        "case_type": "TestToPass",
        "expected_result": "Ok",
        "preconditions": "Pre",
        "comment": "Nota",
        "region": "R9",
    }


def test_headers_in_uppercase_work_end_to_end(make_book):
    headers = [header.upper() for header in MATRIX_HEADERS]
    path = make_book({SHEET: [headers, matrix_row(**FULL)]})
    result = excel.extract_matrix(path, SHEET)
    assert result.cases[0].data["region"] == "R9"


def test_header_warnings_travel_with_the_result(make_book):
    headers = [*MATRIX_HEADERS, "Escenario"]  # repeated header
    path = make_book({SHEET: [headers, matrix_row(**FULL)]})
    result = excel.extract_matrix(path, SHEET)
    assert len(result.warnings) == 1
    assert "Escenario" in result.warnings[0]


# --- errors ---------------------------------------------------------------------
def test_a_sheet_with_headers_but_no_cases_is_an_error(make_book):
    path = make_book({SHEET: [*TITLE_ROWS, MATRIX_HEADERS]})
    with pytest.raises(ExcelImportError, match="no tiene casos de prueba"):
        excel.extract_matrix(path, SHEET)


def test_unknown_or_hidden_sheets_are_rejected(make_book):
    rows = [MATRIX_HEADERS, matrix_row(**FULL)]
    path = make_book({SHEET: rows, "Oculta": rows}, hidden=("Oculta",))
    for name in ("Oculta", "Nada"):
        with pytest.raises(ExcelImportError, match="No existe la hoja visible"):
            excel.extract_matrix(path, name)


def test_a_sheet_without_matrix_headers_is_rejected(make_book):
    path = make_book({SHEET: [["a", "b"], [1, 2]]})
    with pytest.raises(ExcelImportError, match="ninguna fila de encabezados"):
        excel.extract_matrix(path, SHEET)


def test_missing_headers_stop_the_extraction(make_book):
    headers = [header for header in MATRIX_HEADERS if header != "Región"]
    path = make_book({SHEET: [headers]})
    with pytest.raises(ExcelImportError, match="Región"):
        excel.extract_matrix(path, SHEET)


# --- the result as plain data ---------------------------------------------------
def test_the_result_is_plain_data_ready_to_save_later(make_book):
    rows = [matrix_row(**FULL), matrix_row(**{**FULL, "id": 2, "case_name": "Dos"})]
    data = extract(make_book, rows).to_dict()
    assert list(data) == ["sheet", "header_row", "cases", "warnings"]
    assert data["sheet"] == SHEET
    assert data["header_row"] == 3
    assert data["cases"][0] == {"row": 4, **{**FULL, "id": "1"}}
    assert data["cases"][1]["id"] == "2"
    assert json.loads(json.dumps(data)) == data