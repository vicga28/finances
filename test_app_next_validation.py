import json
from datetime import date
from decimal import Decimal
import sys

import pytest

from app_next.validation.compare_exports import main
from app_next.validation.comparison import compare
from app_next.validation.csv_sources import load_source
from app_next.validation.reference import annualize, reconstruct


TODAY = date(2026, 2, 2)
HEADER = "Any;Mes;Dia;Tipus;Categoria;Concepte;Import\n"


def _file(tmp_path, name, content):
    path = tmp_path / f"{name}.csv"
    path.write_text(content, encoding="utf-8-sig")
    return path


def _rows(report, section, item):
    return [row for row in report["seccions"][section]["files"] if row["id"] == item]


def _row(report, section, item, period, key=None):
    return next(row for row in _rows(report, section, item)
                if row.get("periode") == period and (key is None or row.get("clau") == key))


def _n(row, source):
    return Decimal(row["valors"][source]["valor"])


@pytest.fixture
def exports(tmp_path):
    contents = {
        "DATA": HEADER + (
            "2025;12;20;Income;Nomina;Concepte privat nòmina;100\n"
            "2025;12;20;Estalvi;;Concepte privat estalvi;5\n"
            "2025;12;20;Estalvi;<NULL>;Concepte privat nul;6\n"
            "2025;12;20;Estalvi;Fons intern;Concepte privat fons;7\n"
            "2025;12;20;Oci;Compartida;Concepte privat oci;10\n"
            "2026;1;3;Oci;Compartida;Concepte privat oci;-2\n"
            "2026;1;3;Oci;Compartida;Concepte privat oci;-2\n"
            "2026;1;4;Fixe;Compartida;Concepte privat fixe;30\n"
            "2026;2;1;Fixe;Lloguer;Concepte privat lloguer;40\n"
            "2026;2;2;Fixe;Serveis;Concepte privat serveis;10\n"
            "2026;3;2;Fixe;Lloguer;Concepte privat lloguer;-10\n"
            "2027;1;3;Oci;Compartida;Concepte privat futur;8\n"
            "2026;2;30;Oci;Compartida;Concepte privat data;9\n"
            "2026;1;9;Oci;Compartida;Concepte privat import;invàlid\n"
            "2026;1;10;Oci;Compartida;Concepte privat zero;0\n"
        ),
        "bf": ("Any,Mes,Tipus,Categoria,Import\n"
               "2025,12,Income,Nomina,100\n"
               "2025,12,Estalvi,,5\n"
               "2025,12,Oci,Compartida,9\n"
               "2026,1,Oci,Compartida,-1\n"
               "2026,1,Oci,Compartida,-3\n"
               "2026,1,Fixe,Compartida,30\n"
               "2025,12,Fixe,Extra,0\n"),
        "af": ("Any;Tipus;Categoria;Import\n"
               "2025;Income;Nomina;100\n"
               "2025;Estalvi;;5\n"
               "2025;Oci;Compartida;10\n"
               "2026;Oci;Compartida;-3\n"),
        "limits": "Categoria;Limit\nCompartida;50,50\n",
        "last_row": "16\n",
    }
    return {name: _file(tmp_path, name, value) for name, value in contents.items()}


def _audit(exports):
    sources = {name: load_source(path, name, null_category_token="<NULL>") for name, path in exports.items()}
    return compare(sources, today=TODAY, tolerance=Decimal("1e-8"))


def test_reconstruction_is_independent_and_preserves_cutoff_and_signed_amounts(exports):
    source = load_source(exports["DATA"], "DATA", null_category_token="<NULL>")
    monthly = reconstruct(source.rows, TODAY)
    assert monthly[date(2025, 12, 1), "Estalvi", ""] == 5
    assert monthly[date(2026, 1, 1), "Oci", "Compartida"] == -4
    assert monthly[date(2026, 4, 1), "Oci", "Compartida"] == 0
    assert {key[0].year for key in monthly} == {2025, 2026}
    assert annualize(monthly)[date(2026, 1, 1), "Fixe", "Lloguer"] == 30
    assert source.metadata["qualitat"]["data_invalid"] == 1
    assert source.metadata["qualitat"]["Import_invalid"] == 1
    assert source.metadata["qualitat"]["Import_zero"] == 1
    assert [row["Categoria"] for row in source.rows[1:4]] == ["", None, "Fons intern"]


def test_three_sources_benefit_and_reconciliation(exports):
    report = _audit(exports)
    assert "auth" not in sys.modules
    assert not {"visavis_v8", "dataframe", "forecast"} & sys.modules.keys()
    income = _row(report, "E", "ANN-CHT-01", "2025-12-01", "Income")
    assert [_n(income, side) for side in "ABC"] == [100, 100, 100]
    monthly = _row(report, "E", "ANN-CHT-01", "2025-12-01", "Benefici")
    assert [_n(monthly, side) for side in "ABCD"] == [86, 85, 90, 90]
    annual = _row(report, "E", "HIS-CHT-01", "2025-01-01", "Benefici")
    assert [_n(annual, side) for side in "ABCD"] == [85, 85, 90, 90]
    captured_ocio = next(row for row in _rows(report, "B", "B-bf")
                         if row["periode"] == "2026-01-01" and row["clau"][0] == "Oci")
    assert [_n(captured_ocio, side) for side in "ABC"] == [-4, -4, -4]
    assert _rows(report, "B", "B-bf-DUP")[0]["files_A"] == 2
    assert any(row["valors"]["A"]["estat"] == "zero" and row["valors"]["B"]["estat"] == "absent"
               for row in _rows(report, "B", "B-bf"))
    assert any(row["comparacions"]["B-A"]["delta"] == "-1"
               for row in _rows(report, "B", "B-af-vs-bf") if "delta" in row["comparacions"]["B-A"])


def test_discrepancies_and_private_labels(exports):
    report = _audit(exports)
    serialized = json.dumps(report)
    assert "Concepte privat" not in serialized
    assert "Fons intern" not in serialized
    assert "Compartida" not in serialized
    assert all(_rows(report, "D", f"D-{i:02}") for i in range(1, 10))
    savings = _row(report, "D", "D-01", "2025-12-01", ["nul·la", "inclòs"])
    assert [_n(savings, side) for side in "BC"] == [0, 6]
    economic = _row(report, "D", "D-01-ECONOMIC", "2025-12-01", "contribució al cost")
    assert economic["dimensio"] == "econòmica"
    assert [_n(economic, side) for side in "CD"] == [0, 0]
    assert savings["dimensio"] == "registre"
    future = _row(report, "D", "D-02", "2027-01-01", ["Oci", "agregat després del tall"])
    assert future["valors"]["B"]["estat"] == "absent"
    assert future["valors"]["C"]["estat"] == "absent"
    assert _row(report, "D", "D-02-DATA", "2027-01-01", "Oci")["import_DATA"]["valor"] == "8"
    matrix = next(row for row in _rows(report, "F", "ANN-TBL-03") if row["periode"] == "2026-01-01")
    assert [_n(matrix, side) for side in "ABC"] == [26, 26, 26]
    limits = next(row for row in _rows(report, "F", "MON-TBL-01")
                  if row["periode"] == "2026-01-01" and row["clau"][1] == "Diff")
    assert [_n(limits, side) for side in "ABC"] == [Decimal("24.50"), Decimal("24.50"), -26]
    points = [row for row in _rows(report, "F", "HIS-CHT-03") if row["clau"][2] == "X"]
    assert [row["valors"]["B"]["valor"] for row in points] == ["2026-02-01", "2026-03-01"]
    assert [row["valors"]["C"]["valor"] for row in points] == ["2026-02-01", "2026-03-01"]
    assert _row(report, "D", "D-06", "historic", "Primera_data")["valors"]["C"]["valor"] == "2025-12-01"
    detail = next(row for row in _rows(report, "D", "MON-TBL-02")
                  if row["periode"] == "2026-01-01" and row["clau"][0] == "Oci" and row["clau"][2] == "Import")
    assert [_n(detail, side) for side in "BC"] == [26, -4]


def test_partial_deterministic_cli_and_format_detection(tmp_path, capsys):
    data = _file(tmp_path, "DATA", HEADER + "2026;1;3;Oci;Mostra;Mostra;1,234\n")
    with pytest.raises(ValueError, match="ambigua"):
        load_source(data, "DATA")
    assert load_source(data, "DATA", decimal=".").rows[0]["amount"] == 1234
    args = ["--data", str(data), "--date", "2026-02-01", "--format", "DATA:;:,"]
    assert main(args) == 0
    first = capsys.readouterr().out
    assert main(args) == 0
    assert capsys.readouterr().out == first
    report = json.loads(first)
    assert _rows(report, "A", "A-bf")[0]["disponible"] is False
    current = next(row for row in _rows(report, "B", "B-bf") if row.get("periode") == "2026-01-01")
    assert current["valors"]["A"]["estat"] == "font_no_disponible"
    assert current["comparacions"]["C-B"]["estat"] == "igual"
    assert _n(current, "C") == Decimal("1.234")
    assert _rows(report, "E", "ANN-CHT-01")
    assert set(report["seccions"]) == set("ABCDEFG")


def test_csv_rejects_mixed_decimal_and_preserves_explicit_tab_and_quoted_delimiter(tmp_path):
    mixed = _file(tmp_path, "bf", "Any;Mes;Tipus;Categoria;Import\n2026;1;Fixe;X;2,25\n2026;2;Fixe;X;2.25\n")
    with pytest.raises(ValueError, match="mixta"):
        load_source(mixed, "bf")
    tab = _file(tmp_path, "af", "Any\tTipus\tCategoria\tImport\n2026\tFixe\t\"X, Y\"\t-12.40\n")
    source = load_source(tab, "af")
    assert source.metadata["separador"] == "\t"
    assert source.rows[0]["Categoria"] == "X, Y"
    assert source.rows[0]["amount"] == Decimal("-12.40")


def test_day_one_expense_cut_is_distinct_from_profit_cut_and_duration(tmp_path):
    paths = {
        "DATA": _file(tmp_path, "DATA", HEADER +
                      "2026;1;10;Income;Nomina;Sou;100\n2026;2;1;Oci;Sortida;Cine;20\n"),
        "bf": _file(tmp_path, "bf", "Any;Mes;Tipus;Categoria;Import\n"
                    "2026;2;Income;Nomina;100\n2026;2;Oci;Sortida;20\n"),
    }
    sources = {key: load_source(path, key) for key, path in paths.items()}
    report = compare(sources, today=date(2026, 2, 1), tolerance=Decimal("1e-8"))
    profit = _row(report, "E", "ANN-CHT-01", "2026-02-01", "Benefici")
    assert [_n(profit, side) for side in "ABC"] == [80, 80, 80]
    assert not any(row["periode"] == "2026-02-01" for row in _rows(report, "F", "ANN-TBL-03"))
    duration = _row(report, "D", "D-06", "historic", "Dies")
    assert duration["valors"]["A"]["estat"] == "no_disponible"
    assert [_n(duration, side) for side in "BC"] == [31, 31]
    assert _rows(report, "B", "B-af-DISPONIBILITAT")


def test_csv_empty_data_and_no_available_profit(tmp_path):
    path = _file(tmp_path, "DATA", HEADER)
    with pytest.raises(ValueError, match="cap import interpretable"):
        load_source(path, "DATA")


def test_cli_writes_new_external_report_without_overwriting(tmp_path, capsys):
    source = _file(tmp_path, "DATA", HEADER + "2026;1;3;Oci;Mostra;Mostra;10\n")
    output = tmp_path / "report.json"
    args = ["--data", str(source), "--date", "2026-02-02", "--output", str(output)]
    assert main(args) == 0
    payload = output.read_bytes()
    assert json.loads(payload)["esquema"] == "FIN-B07-T02.4/v2"
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2
    assert "fitxer nou" in capsys.readouterr().err
    assert output.read_bytes() == payload
    with pytest.raises(SystemExit) as exc:
        main(["--data", str(source), "--output", "docs/should-not-be-created.json"])
    assert exc.value.code == 2
    assert "fora del repositori" in capsys.readouterr().err


def test_real_shape_money_and_marker_with_explicit_accounting_policy(tmp_path):
    data = _file(tmp_path, "DATA", (
        'Any,Mes,Dia,Tipus,Categoria,Concepte,Import\n'
        '2026,1,1,Oci,X,," -1.234,567 € "\n'
        '2026,1,1,Oci,X,," -1.234,567 € "\n'
        '2026,1.5,2,Oci,X,," - € "\n'
        '2026,1,1,Oci,X,,\n'
        '2026,1,1,Oci,X,,"0,00 €"\n'
    ))
    strict = load_source(data, "DATA")
    assert [row["amount"] for row in strict.rows] == [Decimal("-1234.567")] * 2 + [None, None, Decimal(0)]
    source = load_source(data, "DATA", accounting_dash_zero=True)
    quality = source.metadata["qualitat"]
    assert (quality["data_invalid"], quality["Import_absent"], quality["Import_zero"]) == (1, 1, 2)
    assert source.rows[2]["amount"] == 0
    marker = _file(tmp_path, "last_row", "0\n24\n")
    assert load_source(marker, "last_row").rows == [{"last_row": 24}]


@pytest.mark.parametrize("value", ["garbage", "-", "- €", ""])
def test_failed_amount_column_cannot_create_zero_aggregates(tmp_path, value):
    data = _file(tmp_path, "DATA", HEADER + f"2026;1;1;Oci;X;Y;{value}\n")
    with pytest.raises(ValueError, match="cap import interpretable"):
        load_source(data, "DATA")


def test_four_source_report_keeps_legacy_savings_and_agrees_with_economic_reference(exports):
    report = _audit(exports)
    register = _row(report, "B", "B-bf", "2025-12-01", ["Estalvi", "cat-buit"])
    assert [_n(register, side) for side in "ABC"] == [5, 5, 18]
    assert register["dimensio"] == "registre"
    assert register["discrepancia"] == "D-01"
    assert "D" not in register["valors"]
    benefit = _row(report, "E", "HIS-CHT-01", "2025-01-01", "Benefici")
    assert benefit["dimensio"] == "econòmica"
    assert [_n(benefit, side) for side in "ABCD"] == [85, 85, 90, 90]
    assert benefit["comparacions"]["C-D"]["estat"] == "igual"


def test_unknown_types_are_reported_without_reclassifying_their_existing_cost(tmp_path):
    data = _file(tmp_path, "DATA", HEADER +
                 "2026;1;1;Income;Sou;N;70\n2026;1;1;Tipus reservat;Categoria;N;8\n")
    report = _audit({"DATA": data})
    row = _row(report, "E", "ANN-CHT-01", "2026-01-01", "Benefici")
    assert [_n(row, side) for side in "BCD"] == [70, 62, 62]
    assert _rows(report, "G", "G-TIPUS")[0]["files"] == 1
    assert "Tipus reservat" not in json.dumps(report)


def test_savings_only_export_has_a_monetary_record_and_no_economic_profit(tmp_path):
    data = _file(tmp_path, "DATA", HEADER +
                 "2025;11;2;Estalvi;X;N;12\n2026;1;2;Estalvi;;N;-7\n")
    report = _audit({"DATA": data})
    register = _row(report, "B", "B-bf", "2026-01-01", ["Estalvi", "cat-buit"])
    assert [_n(register, side) for side in "BC"] == [-7, -7]
    assert not [row for row in report["seccions"]["E"]["files"] if row["clau"] == "Benefici"]
    for row in _rows(report, "D", "D-01-ECONOMIC"):
        assert [_n(row, side) for side in "CD"] == [0, 0]
