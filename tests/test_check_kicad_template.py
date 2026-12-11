import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_kicad_template.py"
spec = importlib.util.spec_from_file_location("check_kicad_template", SCRIPT)
ckt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ckt)

TEMPLATE = ckt.load_template()
FIELDS = TEMPLATE["fields"]


def pro_data(fields=None, version="1", ptype="empresa"):
    names = FIELDS if fields is None else fields
    return {
        "meta": {"version": 3},
        "schematic": {"drawing": {"field_names": [
            {"name": n, "url": False, "visible": False} for n in names]}},
        "text_variables": {"EC_TEMPLATE_VERSION": version, "EC_PROJECT_TYPE": ptype},
        "zeta": 1,
    }


KIBOT_FULL = """kibot:
  version: 1

outputs:
  - name: 'other'
    type: pdf_sch_print

  - name: 'bom_csv'
    type: bom
    options:
      format: CSV
      columns:
        - Row
        - field: Value
          name: Value
        - field: LCSC#
          name: 'LCSC#'
        - field: Proveedor
          name: Proveedor
        - field: manf#
          name: manf#
        - field: manf#_alt
          name: manf#_alt
        - field: Proveedor_alt
          name: Proveedor_alt

  - name: 'position'
    type: position
"""


def sym(ref, lib="Device:R", props=None, extra=""):
    props = props or {}
    body = '\t(symbol\n\t\t(lib_id "%s")\n\t\t(at 0 0 0)\n%s' % (lib, extra)
    body += '\t\t(property "Reference" "%s"\n\t\t\t(at 0 0 0)\n\t\t)\n' % ref
    for k, v in props.items():
        body += '\t\t(property "%s" "%s"\n\t\t\t(at 0 0 0)\n\t\t)\n' % (k, v)
    return body + "\t)\n"


def sch(*symbols):
    return ('(kicad_sch\n\t(version 20250114)\n\t(lib_symbols\n'
            '\t\t(symbol "Device:R"\n\t\t\t(property "Reference" "R")\n\t\t)\n\t)\n'
            + "".join(symbols) + ")\n")


def make_repo(tmp_path, pro=None, kibot=KIBOT_FULL, schematic=None, with_kibot=True):
    hw = tmp_path / "hardware"
    (hw / "board").mkdir(parents=True)
    if with_kibot:
        (hw / "electroniccats_sch.kibot.yaml").write_text(kibot, encoding="utf-8")
    p = hw / "board" / "board.kicad_pro"
    p.write_text(json.dumps(pro or pro_data(), indent=2) + "\n", encoding="utf-8")
    if schematic is None:
        schematic = sch(sym("R1", props={"LCSC#": "C25804", "Proveedor": "LCSC", "manf#": "X"}))
    (hw / "board" / "board.kicad_sch").write_text(schematic, encoding="utf-8")
    return tmp_path


def messages(issues, severity=None, file=None):
    return [i["message"] for i in issues
            if (severity is None or i["severity"] == severity)
            and (file is None or i["file"] == file)]


def run(tmp_path, *args):
    return ckt.main([str(tmp_path), *args])


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


# ---- plantilla ----

def test_template_is_read_from_files():
    assert FIELDS == ["LCSC#", "Proveedor", "manf#", "manf#_alt", "Proveedor_alt"]
    assert TEMPLATE["version"] == "1"
    assert set(TEMPLATE["columns"]) == set(FIELDS)


# ---- tokenizador ----

def test_tokenizer_distinguishes_strings_and_atoms():
    tree = ckt.parse_sexpr('(a (b "x (y) \\"z\\"") yes)')
    assert tree[0] == "a" and tree[2] == "yes"
    assert tree[1][1] == 'x (y) "z"'
    assert type(tree[2]) is ckt.Atom and type(tree[1][1]) is str


# ---- limpio ----

def test_clean_repo_passes(tmp_path, capsys):
    repo = make_repo(tmp_path)
    assert run(repo) == 0
    assert "0 errores, 0 avisos" in capsys.readouterr().out


# ---- KiBot ----

def test_kibot_missing_file_is_error(tmp_path):
    repo = make_repo(tmp_path, with_kibot=False)
    issues = ckt.run_checks(repo, TEMPLATE)
    assert any("no existe" in m for m in messages(issues, "error", "hardware/electroniccats_sch.kibot.yaml"))
    assert run(repo) == 1


def test_kibot_missing_column_and_wrong_name(tmp_path):
    kibot = KIBOT_FULL.replace("""        - field: manf#_alt
          name: manf#_alt
""", "").replace("name: Proveedor\n", "name: Supplier\n")
    repo = make_repo(tmp_path, kibot=kibot)
    msgs = messages(ckt.run_checks(repo, TEMPLATE), "error", "hardware/electroniccats_sch.kibot.yaml")
    assert any("falta la columna del campo manf#_alt" in m for m in msgs)
    assert any('"Supplier"' in m and "Proveedor" in m for m in msgs)
    assert len(msgs) == 2


def test_kibot_without_bom_csv_output(tmp_path):
    repo = make_repo(tmp_path, kibot="kibot:\n  version: 1\noutputs:\n  - name: 'x'\n    type: y\n")
    msgs = messages(ckt.run_checks(repo, TEMPLATE), "error", "hardware/electroniccats_sch.kibot.yaml")
    assert msgs and "bom_csv" in msgs[0]


def test_kibot_other_output_columns_are_ignored(tmp_path):
    other = KIBOT_FULL.replace("'bom_csv'", "'bom_xlsx'")
    repo = make_repo(tmp_path, kibot=other)
    assert messages(ckt.run_checks(repo, TEMPLATE), "error", "hardware/electroniccats_sch.kibot.yaml")


# ---- proyecto ----

def test_pro_missing_fields_version_and_type(tmp_path):
    pro = pro_data(fields=["LCSC#", "manf#"], version="", ptype="")
    pro["text_variables"].pop("EC_TEMPLATE_VERSION")
    repo = make_repo(tmp_path, pro=pro)
    msgs = messages(ckt.run_checks(repo, TEMPLATE), "error", "hardware/board/board.kicad_pro")
    assert sum("falta el campo" in m for m in msgs) == 3
    assert any("falta EC_TEMPLATE_VERSION" in m for m in msgs)
    assert any("debe elegir" in m for m in msgs)


def test_pro_old_version_is_error_and_newer_is_ok(tmp_path):
    repo = make_repo(tmp_path, pro=pro_data(version="0"))
    assert any("EC_TEMPLATE_VERSION es 0" in m for m in messages(ckt.run_checks(repo, TEMPLATE), "error"))
    (repo / "hardware/board/board.kicad_pro").write_text(json.dumps(pro_data(version="9")))
    assert not messages(ckt.run_checks(repo, TEMPLATE), "error")


def test_pro_invalid_project_type(tmp_path):
    repo = make_repo(tmp_path, pro=pro_data(ptype="otro"))
    assert any('"otro"' in m for m in messages(ckt.run_checks(repo, TEMPLATE), "error"))


# ---- esquemáticos ----

def test_schematic_checks(tmp_path):
    schematic = sch(
        sym("R1", props={"LCSC#": "C1", "Proveedor": "LCSC", "manf#": "A"}),  # bueno
        sym("R2", props={"LCSC": "C2", "MPN": "B"}),                          # alias, sin canónicos
        sym("R3", props={"LCSC#": "-", "manf#": "NULL"}),                     # vacíos
        sym("R4", extra="\t\t(dnp yes)\n"),                                   # DNP
        sym("R5", extra="\t\t(in_bom no)\n"),                                 # fuera de BOM
        sym("R6", extra="\t\t(exclude_from_bom yes)\n"),                      # fuera de BOM
        sym("#PWR1", lib="power:GND"),                                        # power
        sym("C1", lib="Device:C", props={"LCSC#": "C3", "manf#_alt": "Z"}),   # alt a medias
        sym("C2", lib="Device:C", props={"manf#": "Q", "Mpn": "Q", "supplier": "LCSC"}),
    )
    repo = make_repo(tmp_path, schematic=schematic)
    issues = ckt.run_checks(repo, TEMPLATE)
    f = "hardware/board/board.kicad_sch"
    errors = messages(issues, "error", f)
    warns = messages(issues, "aviso", f)
    assert len(errors) == 2
    assert any(m.startswith("R2") for m in errors) and any(m.startswith("R3") for m in errors)
    assert any('"LCSC" en lugar de "LCSC#" en 1 símbolo' in m for m in warns)
    assert any('"MPN" en lugar de "manf#" en 2 símbolos' in m for m in warns)
    assert any('"supplier" en lugar de "Proveedor"' in m for m in warns)
    assert any(m.startswith("C1") and "Proveedor_alt" in m for m in warns)
    assert not any("R4" in m or "R5" in m or "R6" in m or "PWR" in m for m in errors + warns)


def test_alias_reported_once_per_file(tmp_path):
    schematic = sch(*[sym("R%d" % i, props={"MPN": "x", "LCSC#": "C"}) for i in range(1, 6)])
    repo = make_repo(tmp_path, schematic=schematic)
    warns = messages(ckt.run_checks(repo, TEMPLATE), "aviso")
    assert len([m for m in warns if "MPN" in m]) == 1 and "5 símbolos" in warns[0]


def test_lib_symbols_are_not_checked(tmp_path):
    repo = make_repo(tmp_path, schematic=sch())
    assert not messages(ckt.run_checks(repo, TEMPLATE), "error")


def test_hierarchical_sheet_is_followed_and_orphans_skipped(tmp_path):
    root = sch(sym("R1", props={"LCSC#": "C"})).rstrip()[:-1] + (
        '\t(sheet\n\t\t(property "Sheetname" "s")\n\t\t(property "Sheetfile" "sub.kicad_sch")\n\t)\n)\n')
    repo = make_repo(tmp_path, schematic=root)
    (repo / "hardware/board/sub.kicad_sch").write_text(sch(sym("R9")), encoding="utf-8")
    (repo / "hardware/board/orphan.kicad_sch").write_text(sch(sym("R8")), encoding="utf-8")
    issues = ckt.run_checks(repo, TEMPLATE)
    assert messages(issues, "error", "hardware/board/sub.kicad_sch")
    assert not [i for i in issues if i["file"].endswith("orphan.kicad_sch")]


# ---- salida y códigos ----

def test_exit_code_warnings_only_is_zero(tmp_path, capsys):
    repo = make_repo(tmp_path, schematic=sch(sym("R1", props={"MPN": "x", "LCSC#": "C", "Proveedor": "LCSC"})))
    assert run(repo) == 0
    assert "0 errores, 1 avisos" in capsys.readouterr().out


def test_exit_code_errors_is_one(tmp_path, capsys):
    repo = make_repo(tmp_path, schematic=sch(sym("R1")))
    assert run(repo) == 1
    out = capsys.readouterr().out
    assert "hardware/board/board.kicad_sch" in out and "1 errores, 0 avisos" in out


def test_missing_repo_exit_code(tmp_path):
    assert ckt.main([str(tmp_path / "nope")]) == 2


def test_json_output(tmp_path, capsys):
    repo = make_repo(tmp_path, schematic=sch(sym("R1")))
    assert run(repo, "--json") == 1
    data = json.loads(capsys.readouterr().out)
    assert isinstance(data, list) and data[0].keys() >= {"file", "severity", "message"}
    assert any(d["severity"] == "error" for d in data)


# ---- --fix ----

def broken_repo(tmp_path):
    kibot = KIBOT_FULL.replace("""        - field: manf#_alt
          name: manf#_alt
""", "").replace("name: Proveedor\n", "name: Supplier\n")
    pro = pro_data(fields=["LCSC#"], version="0", ptype="")
    return make_repo(tmp_path, pro=pro, kibot=kibot,
                     schematic=sch(sym("R1", props={"MPN": "x"})))


def test_fix_repairs_structure(tmp_path, capsys):
    repo = broken_repo(tmp_path)
    run(repo, "--fix", "--project-type", "catalogo")
    out = capsys.readouterr().out
    assert "Cambios aplicados" in out and "EC_PROJECT_TYPE = catalogo" in out
    issues = ckt.run_checks(repo, TEMPLATE)
    # Solo quedan los errores de datos del esquemático.
    assert {i["file"] for i in issues if i["severity"] == "error"} == {"hardware/board/board.kicad_sch"}
    data = json.loads((repo / "hardware/board/board.kicad_pro").read_text())
    assert data["text_variables"] == {"EC_TEMPLATE_VERSION": "1", "EC_PROJECT_TYPE": "catalogo"}
    assert data["schematic"]["drawing"]["field_names"][-1] == {"name": "Proveedor_alt", "url": False, "visible": False}
    assert list(data) == ["meta", "schematic", "text_variables", "zeta"]
    text = (repo / "hardware/board/board.kicad_pro").read_text()
    assert text.endswith("}\n") and '\n  "meta"' in text


def test_fix_keeps_rest_of_kibot_identical(tmp_path):
    repo = broken_repo(tmp_path)
    ckt.run_fix(repo, TEMPLATE, None)
    new = (repo / "hardware/electroniccats_sch.kibot.yaml").read_text()
    old_lines = [l for l in KIBOT_FULL.splitlines() if "Proveedor" not in l or "alt" in l]
    for line in old_lines:
        assert line in new.splitlines()
    assert "name: Supplier" not in new and "field: manf#_alt" in new
    assert new.startswith("kibot:\n  version: 1\n") and new.endswith("    type: position\n")


def test_fix_is_idempotent(tmp_path, capsys):
    repo = broken_repo(tmp_path)
    run(repo, "--fix", "--project-type", "empresa")
    capsys.readouterr()
    after_first = snapshot(repo)
    run(repo, "--fix", "--project-type", "empresa")
    out = capsys.readouterr().out
    assert snapshot(repo) == after_first
    assert "Cambios aplicados" not in out


def test_fix_never_touches_schematics(tmp_path):
    repo = broken_repo(tmp_path)
    before = {k: v for k, v in snapshot(repo).items() if k.endswith(".kicad_sch")}
    run(repo, "--fix", "--project-type", "empresa")
    after = {k: v for k, v in snapshot(repo).items() if k.endswith(".kicad_sch")}
    assert before == after and before


def test_fix_without_project_type_leaves_type_alone(tmp_path):
    repo = broken_repo(tmp_path)
    run(repo, "--fix")
    data = json.loads((repo / "hardware/board/board.kicad_pro").read_text())
    assert data["text_variables"]["EC_PROJECT_TYPE"] == ""
    assert data["text_variables"]["EC_TEMPLATE_VERSION"] == "1"


def test_fix_does_not_overwrite_valid_project_type(tmp_path):
    repo = make_repo(tmp_path, pro=pro_data(ptype="catalogo"))
    run(repo, "--fix", "--project-type", "empresa")
    data = json.loads((repo / "hardware/board/board.kicad_pro").read_text())
    assert data["text_variables"]["EC_PROJECT_TYPE"] == "catalogo"


def test_fix_clean_repo_changes_nothing(tmp_path):
    repo = make_repo(tmp_path)
    before = snapshot(repo)
    run(repo, "--fix")
    assert snapshot(repo) == before


def test_fix_kibot_preserves_crlf(tmp_path):
    kibot = KIBOT_FULL.replace("""        - field: manf#_alt
          name: manf#_alt
""", "").replace("\n", "\r\n")
    repo = make_repo(tmp_path)
    (repo / "hardware/electroniccats_sch.kibot.yaml").write_bytes(kibot.encode())
    ckt.run_fix(repo, TEMPLATE, None)
    raw = (repo / "hardware/electroniccats_sch.kibot.yaml").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") and b"field: manf#_alt" in raw


# ---- Proveedor (revisión de Darcko en el PR #4) ----

def test_lcsc_without_supplier_is_one_warning_per_schematic(tmp_path):
    schematic = sch(
        *[sym("C%d" % i, lib="Device:C", props={"LCSC#": "C%d" % i, "manf#": "X"}) for i in range(1, 15)],
        sym("R1", props={"LCSC#": "C9", "Proveedor": "LCSC", "manf#": "A"}),
        sym("R2", props={"LCSC#": "C9", "Proveedor": "-", "manf#": "A"}),        # vacío cuenta como sin
        sym("R3", props={"manf#": "A"}),                                          # sin LCSC#: no aplica
        sym("R4", props={"LCSC#": "C9"}, extra="\t\t(dnp yes)\n"),               # DNP: no aplica
    )
    repo = make_repo(tmp_path, schematic=schematic)
    warns = [m for m in messages(ckt.run_checks(repo, TEMPLATE), "aviso") if "sin Proveedor" in m]
    assert len(warns) == 1
    assert "15 símbolos" in warns[0]
    assert warns[0].count(",") < 15  # la lista se corta
    assert "C1, C2" in warns[0] and "R2" not in warns[0].split(":")[0]
    assert "R1" not in warns[0] and "R3" not in warns[0] and "R4" not in warns[0]
    assert "y 5 más" in warns[0]


def test_lcsc_with_a_distributor_as_supplier_is_a_warning_per_symbol(tmp_path):
    schematic = sch(
        sym("U1", props={"LCSC#": "C1", "Proveedor": "Mouser", "manf#": "A"}),
        sym("U2", props={"LCSC#": "C2", "Proveedor": "lcsc", "manf#": "B"}),     # mayúsculas no importan
        sym("U3", props={"LCSC#": "C3", "Proveedor": "JLCPCB", "manf#": "C"}),   # JLCPCB monta piezas de LCSC
        sym("U4", props={"manf#": "D", "Proveedor": "DigiKey"}),                 # sin LCSC#: no aplica
    )
    repo = make_repo(tmp_path, schematic=schematic)
    warns = messages(ckt.run_checks(repo, TEMPLATE), "aviso")
    supplier = [m for m in warns if "Proveedor_alt" in m and "LCSC#" in m]
    assert len(supplier) == 1
    assert supplier[0].startswith("U1") and '"Mouser"' in supplier[0]


def test_single_symbol_without_supplier_uses_singular(tmp_path):
    repo = make_repo(tmp_path, schematic=sch(sym("R1", props={"LCSC#": "C1", "manf#": "A"})))
    warns = [m for m in messages(ckt.run_checks(repo, TEMPLATE), "aviso") if "sin Proveedor" in m]
    assert warns == ["LCSC# sin Proveedor en 1 símbolo: R1"]


def test_missing_part_number_suggests_excluding_from_bom(tmp_path):
    repo = make_repo(tmp_path, schematic=sch(sym("TP1", lib="Connector:TestPoint")))
    errors = messages(ckt.run_checks(repo, TEMPLATE), "error")
    assert any(m.startswith("TP1") and "Excluir de la lista de materiales" in m for m in errors)
