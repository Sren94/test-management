import json
import random

import pytest

from apps.imports import excel
from apps.imports.excel import MATRIX, STEPS, ExcelImportError, find_headers, normalize

from .samples import MATRIX_HEADERS, STEPS_HEADERS, STEPS_REQUIRED


def section(name):
    return excel.load_dictionary()[name]


# --- normalization ------------------------------------------------------------
def test_normalize_handles_every_kind_of_header_noise():
    cases = {
        "NO.": "no",
        "Región": "region",
        "  REGIÓN ": "region",
        "Módulo ": "modulo",
        "Resultado\nEsperado": "resultado esperado",
        "Resultado    esperado": "resultado esperado",
        "ID - Paso": "id-paso",
        "ID-Paso": "id-paso",
        "CRD / Addendum": "crd/addendum",
        "CRD/Addendum": "crd/addendum",
        "Vertical/Dominio": "vertical/dominio",
        "Ajuste Solicitado por:": "ajuste solicitado por",
        "Vertical(es)": "vertical(es)",
        None: "",
        "": "",
        12: "12",
    }
    for raw, expected in cases.items():
        assert normalize(raw) == expected, raw


# --- the dictionary -----------------------------------------------------------
def test_the_dictionary_has_both_sections():
    assert set(excel.load_dictionary()) == {MATRIX, STEPS}


def test_matrix_requires_its_ten_headers():
    labels = [spec.label for spec in section(MATRIX).required]
    assert labels == [
        "NO.", "Bloque", "Escenario", "Complejidad", "Nombre del caso de Prueba",
        "Tipo de Caso de Prueba", "Resultado Esperado", "Precondiciones", "Comentario", "Región",
    ]
    assert len(section(MATRIX).fields) == 10  # nothing optional in the matrix


def test_steps_has_nine_required_and_twenty_nine_optional():
    steps = section(STEPS)
    assert [spec.label for spec in steps.required] == STEPS_REQUIRED
    assert len(steps.fields) == 38
    assert len([spec for spec in steps.fields if not spec.required]) == 29


def test_every_column_of_the_real_steps_sheet_is_in_the_dictionary():
    variants = section(STEPS).variants
    unknown = [header for header in STEPS_HEADERS if normalize(header) not in variants]
    assert unknown == []
    keys = [variants[normalize(header)] for header in STEPS_HEADERS]
    assert len(set(keys)) == 38  # each one maps to a different field


def test_id_and_step_id_are_different_fields():
    variants = section(STEPS).variants
    assert variants[normalize("ID")] == "id"
    assert variants[normalize("ID-Paso")] == "step_id"
    assert variants[normalize("ID - Paso")] == "step_id"
    assert variants[normalize("ID Paso")] == "step_id"


def test_the_matrix_block_accepts_its_variants():
    variants = section(MATRIX).variants
    for header in ("Bloque", "Vertical", "Dominio", "Vertical/Dominio", "Vertical / Dominio"):
        assert variants[normalize(header)] == "block", header


def test_a_text_that_belongs_to_two_fields_is_a_configuration_error(tmp_path, monkeypatch):
    bad = {
        "matrix": {
            "title": "x",
            "fields": {
                "a": {"label": "Alfa", "variants": ["Compartido"]},
                "b": {"label": "Beta", "variants": ["compartido"]},
            },
        }
    }
    broken = tmp_path / "headers.json"
    broken.write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(excel, "DICTIONARY_FILE", broken)
    excel.load_dictionary.cache_clear()
    try:
        with pytest.raises(ValueError, match="compartido"):
            excel.load_dictionary()
    finally:
        monkeypatch.undo()
        excel.load_dictionary.cache_clear()


# --- the real matrix sheet shape ----------------------------------------------
TITLE_ROWS = [["", "", "F-00.04.0A.04.01-003 - 649266 ACTUALIZACION"], []]  # rows 1 and 2


def test_matrix_headers_on_row_three_with_a_title_above(open_sheet):
    _, sheet = open_sheet([*TITLE_ROWS, MATRIX_HEADERS, [1, "SVA"]])
    headers = find_headers(sheet, section(MATRIX))
    assert headers.row == 3
    assert headers.columns == {
        "id": 0, "block": 1, "scenario": 2, "complexity": 3, "case_name": 4,
        "case_type": 5, "expected_result": 6, "preconditions": 7, "comment": 8, "region": 9,
    }
    assert headers.optional_found == []
    assert headers.warnings == []


def test_the_extra_column_is_ignored(open_sheet):
    _, sheet = open_sheet([*TITLE_ROWS, MATRIX_HEADERS])
    headers = find_headers(sheet, section(MATRIX))
    assert 10 not in headers.columns.values()  # 'Ajuste Solicitado por:'


def test_headers_in_any_order(open_sheet):
    shuffled = MATRIX_HEADERS[:]
    random.Random(7).shuffle(shuffled)
    _, sheet = open_sheet([shuffled])
    headers = find_headers(sheet, section(MATRIX))
    assert len(headers.columns) == 10
    for key, index in headers.columns.items():
        assert section(MATRIX).variants[normalize(shuffled[index])] == key


def test_headers_in_uppercase_lowercase_and_without_accents(open_sheet):
    for transform in (str.upper, str.lower):
        row = [transform(header) for header in MATRIX_HEADERS]
        _, sheet = open_sheet([row])
        assert len(find_headers(sheet, section(MATRIX)).columns) == 10
    plain = ["No", "Bloque", "Escenario", "Complejidad", "Nombre del caso de prueba",
             "Tipo de caso de prueba", "Resultado esperado", "Precondiciones", "Comentario",
             "Region"]
    _, sheet = open_sheet([plain])
    assert len(find_headers(sheet, section(MATRIX)).columns) == 10


def test_the_header_row_can_be_further_down(open_sheet):
    rows = [[], [], [], [], [], [], [], ["Otro título"], [], MATRIX_HEADERS]
    _, sheet = open_sheet(rows)
    assert find_headers(sheet, section(MATRIX)).row == 10


def test_a_header_row_beyond_the_scanned_rows_is_not_found(open_sheet):
    rows = [[] for _ in range(60)] + [MATRIX_HEADERS]
    _, sheet = open_sheet(rows)
    with pytest.raises(ExcelImportError, match="ninguna fila de encabezados"):
        find_headers(sheet, section(MATRIX))


def test_a_missing_required_header_is_reported_by_name(open_sheet):
    without_region = [header for header in MATRIX_HEADERS if header != "Región"]
    _, sheet = open_sheet([[], without_region])
    with pytest.raises(ExcelImportError) as error:
        find_headers(sheet, section(MATRIX))
    message = str(error.value)
    assert "Región" in message
    assert "fila más parecida es la 2" in message


def test_several_missing_headers_are_all_listed(open_sheet):
    partial = ["NO.", "Escenario", "Complejidad"]
    _, sheet = open_sheet([partial])
    with pytest.raises(ExcelImportError) as error:
        find_headers(sheet, section(MATRIX))
    for label in ("Bloque", "Nombre del caso de Prueba", "Región", "Comentario"):
        assert label in str(error.value)


def test_an_empty_sheet_has_no_header_row(open_sheet):
    _, sheet = open_sheet([[], [None, None]])
    with pytest.raises(ExcelImportError, match="ninguna fila de encabezados"):
        find_headers(sheet, section(MATRIX))


def test_a_repeated_header_uses_the_first_column_and_warns(open_sheet):
    row = [*MATRIX_HEADERS, "Escenario"]
    _, sheet = open_sheet([row])
    headers = find_headers(sheet, section(MATRIX))
    assert headers.columns["scenario"] == 2
    assert len(headers.warnings) == 1
    assert "Escenario" in headers.warnings[0]


def test_block_and_vertical_together_use_the_first_one_and_warn(open_sheet):
    row = [*MATRIX_HEADERS, "Vertical"]
    _, sheet = open_sheet([row])
    headers = find_headers(sheet, section(MATRIX))
    assert headers.columns["block"] == 1
    assert len(headers.warnings) == 1


# --- the real steps sheet shape -----------------------------------------------
BAND_ROW = [None, "DOCUMENTOS", None, None, None, None, "PROCESO", None, None, "GERENCIAS"]


def test_all_thirty_eight_steps_headers_with_a_band_row_above(open_sheet):
    _, sheet = open_sheet([[], BAND_ROW, STEPS_HEADERS, [1, "N/A"]])
    headers = find_headers(sheet, section(STEPS))
    assert headers.row == 3
    assert len(headers.columns) == 38
    assert len(headers.optional_found) == 29
    assert headers.warnings == []


def test_id_and_id_paso_land_in_different_columns(open_sheet):
    _, sheet = open_sheet([STEPS_HEADERS])
    columns = find_headers(sheet, section(STEPS)).columns
    assert columns["id"] == 0
    assert columns["step_id"] == 29
    assert columns["name"] == 25
    assert columns["action"] == 30
    assert columns["expected_result"] == 31
    assert columns["comments"] == 32


def test_headers_with_trailing_spaces_are_found(open_sheet):
    _, sheet = open_sheet([STEPS_HEADERS])
    columns = find_headers(sheet, section(STEPS)).columns
    for key in ("module", "bp", "bp_management", "legacy", "legacy_manager", "designed_by"):
        assert key in columns, key


def test_only_the_nine_required_headers_is_enough(open_sheet):
    _, sheet = open_sheet([STEPS_REQUIRED])
    headers = find_headers(sheet, section(STEPS))
    assert len(headers.columns) == 9
    assert headers.optional_found == []
    assert headers.warnings == []  # optional headers missing: no warnings


def test_optional_headers_that_exist_are_reported(open_sheet):
    row = [*STEPS_REQUIRED, "Folio SISAP", "Prioridad", "Columna rara"]
    _, sheet = open_sheet([row])
    headers = find_headers(sheet, section(STEPS))
    assert headers.optional_found == ["sisap_folio", "priority"]


def test_a_missing_required_steps_header_is_reported(open_sheet):
    row = [header for header in STEPS_HEADERS if header != "Datos de entrada"]
    _, sheet = open_sheet([row])
    with pytest.raises(ExcelImportError, match="Datos de entrada"):
        find_headers(sheet, section(STEPS))


def test_steps_headers_in_any_order(open_sheet):
    shuffled = STEPS_HEADERS[:]
    random.Random(3).shuffle(shuffled)
    _, sheet = open_sheet([shuffled])
    headers = find_headers(sheet, section(STEPS))
    assert len(headers.columns) == 38
    assert headers.columns["step_id"] == shuffled.index("ID-Paso")


def test_the_sheet_of_one_kind_is_not_taken_for_the_other(open_sheet):
    _, matrix_sheet = open_sheet([MATRIX_HEADERS])
    with pytest.raises(ExcelImportError):
        find_headers(matrix_sheet, section(STEPS))
    _, steps_sheet = open_sheet([STEPS_HEADERS])
    with pytest.raises(ExcelImportError):
        find_headers(steps_sheet, section(MATRIX))


def test_a_sheet_without_headers_is_not_a_match(open_sheet):
    rows = [[1, "Ingresar a SISACT", "Se muestra interfaz"], [2, "Clic en el icono", "Se despliegan"]]
    _, sheet = open_sheet(rows)
    for name in (MATRIX, STEPS):
        with pytest.raises(ExcelImportError):
            find_headers(sheet, section(name))


# --- workbook helpers ---------------------------------------------------------
def test_hidden_sheets_are_not_offered(make_book):
    path = make_book(
        {"ESCENARIOS": [MATRIX_HEADERS], "LAYOUT": [["x"]], "Data": [["y"]]},
        hidden=("LAYOUT", "Data"),
    )
    workbook = excel.open_workbook(path)
    assert [sheet.title for sheet in excel.visible_sheets(workbook)] == ["ESCENARIOS"]


def test_get_sheet_finds_visible_sheets_only(make_book):
    path = make_book({"Visible": [["a"]], "Oculta": [["b"]]}, hidden=("Oculta",))
    workbook = excel.open_workbook(path)
    assert excel.get_sheet(workbook, "Visible").title == "Visible"
    for name in ("Oculta", "No existe"):
        with pytest.raises(ExcelImportError, match="No existe la hoja visible"):
            excel.get_sheet(workbook, name)


def test_a_file_that_is_not_an_xlsx_is_rejected(tmp_path):
    fake = tmp_path / "fake.xlsx"
    fake.write_text("esto no es un excel", encoding="utf-8")
    with pytest.raises(ExcelImportError, match="No se pudo leer el archivo"):
        excel.open_workbook(fake)