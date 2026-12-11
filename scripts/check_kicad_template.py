#!/usr/bin/env python3
"""Revisa un repo de hardware contra la plantilla de Electronic Cats.

Uso:
    python scripts/check_kicad_template.py <ruta_repo> [--fix]
        [--project-type catalogo|empresa] [--json]

Solo usa la biblioteca estándar. Los nombres de campo, la versión de la
plantilla y las columnas de KiBot se leen de los archivos de la plantilla
de este repo, no están escritos aquí.

Código de salida: 1 si hay errores, 0 si solo hay avisos o nada.
"""
import argparse
import json
import re
import sys
from pathlib import Path

TEMPLATE_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PRO = TEMPLATE_ROOT / "kicad-template" / "ElectronicCats" / "ElectronicCats.kicad_pro"
TEMPLATE_KIBOT = TEMPLATE_ROOT / "hardware" / "electroniccats_sch.kibot.yaml"
KIBOT_REL = Path("hardware") / "electroniccats_sch.kibot.yaml"
KIBOT_OUTPUT = "bom_csv"

PROJECT_TYPES = ("catalogo", "empresa")
EMPTY_VALUES = {"", "-", "NULL", "NONE", "N/A", "~"}
# Valores de Proveedor que corresponden a una pieza con LCSC# (JLCPCB monta piezas de LCSC).
LCSC_SUPPLIERS = {"LCSC", "JLCPCB"}
# Cuántas referencias se listan en un aviso agrupado antes de cortar con "y N más".
MAX_REFS_LISTED = 10

# Alias conocidos, en minúsculas, y el campo de la plantilla al que equivalen.
ALIASES = {
    "lcsc": "LCSC#",
    "#lcsc": "LCSC#",
    "lcsc part": "LCSC#",
    "jlcpcb": "LCSC#",
    "mpn": "manf#",
    "mnfr#": "manf#",
    "manufacturer part number": "manf#",
    "mfr.part": "manf#",
    "manf": "manf#",
    "supplier": "Proveedor",
}

ERROR = "error"
WARNING = "aviso"


# ---------------------------------------------------------------------------
# Plantilla
# ---------------------------------------------------------------------------

def load_template():
    """Lee de la plantilla los campos, la versión y las columnas de KiBot."""
    pro = json.loads(TEMPLATE_PRO.read_text(encoding="utf-8"))
    fields = [f["name"] for f in pro["schematic"]["drawing"]["field_names"]]
    version = str(pro["text_variables"]["EC_TEMPLATE_VERSION"])
    lines = TEMPLATE_KIBOT.read_text(encoding="utf-8").splitlines(keepends=True)
    block = find_bom_columns(lines)
    if block is None:
        raise SystemExit("La plantilla no tiene columnas en %s" % KIBOT_OUTPUT)
    columns = {}
    for entry in block["entries"]:
        if entry["field"] in fields:
            columns[entry["field"]] = entry["name"]
    missing = [f for f in fields if f not in columns]
    if missing:
        raise SystemExit("La plantilla de KiBot no define columnas para: %s" % ", ".join(missing))
    return {"fields": fields, "version": version, "columns": columns}


# ---------------------------------------------------------------------------
# Lector de líneas para la sección columns de bom_csv
# ---------------------------------------------------------------------------

def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _strip_comment(text):
    return re.sub(r"\s+#.*$", "", text).rstrip()


def find_bom_columns(lines):
    """Ubica las columnas de la salida bom_csv.

    Devuelve None si no hay salida o no tiene columns. Si existe devuelve
    un dict con las entradas y la línea donde termina la lista.
    """
    name_re = re.compile(r"^(\s*)-\s*name:\s*['\"]?%s['\"]?\s*(#.*)?$" % re.escape(KIBOT_OUTPUT))
    start = None
    for i, line in enumerate(lines):
        if name_re.match(line.rstrip("\r\n")):
            start = i
            break
    if start is None:
        return None
    dash = _indent(lines[start])
    end = len(lines)
    for j in range(start + 1, len(lines)):
        s = lines[j].strip()
        if not s or s.startswith("#"):
            continue
        ind = _indent(lines[j])
        if ind < dash or (ind == dash and s.startswith("-")):
            end = j
            break
    col_idx = None
    for j in range(start + 1, end):
        if re.match(r"^\s*columns:\s*(#.*)?$", lines[j].rstrip("\r\n")):
            col_idx = j
            break
    if col_idx is None:
        return None
    key_ind = _indent(lines[col_idx])
    entries = []
    list_end = col_idx + 1
    cur = None
    entry_dash = None
    for j in range(col_idx + 1, end):
        raw = lines[j].rstrip("\r\n")
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        ind = _indent(raw)
        if ind < key_ind or (ind == key_ind and not s.startswith("-")):
            break
        if s.startswith("-") and (entry_dash is None or ind == entry_dash):
            entry_dash = ind
            body = _strip_comment(s[1:].strip())
            cur = {"start": j, "end": j, "dash": ind, "field": None, "name": None,
                   "field_line": None, "name_line": None, "plain": None, "inline": False}
            if body.startswith("{") and body.endswith("}"):
                cur["inline"] = True
                for part in body[1:-1].split(","):
                    if ":" in part:
                        k, v = part.split(":", 1)
                        if k.strip() in ("field", "name"):
                            cur[k.strip()] = _unquote(v)
            elif ":" in body and re.match(r"^[A-Za-z_]+\s*:", body):
                k, v = body.split(":", 1)
                if k.strip() in ("field", "name"):
                    cur[k.strip()] = _unquote(v)
                    cur[k.strip() + "_line"] = j
            else:
                cur["plain"] = _unquote(body)
            entries.append(cur)
        elif cur is not None:
            body = _strip_comment(s)
            m = re.match(r"^(field|name):\s*(.*)$", body)
            if m:
                cur[m.group(1)] = _unquote(m.group(2))
                cur[m.group(1) + "_line"] = j
        if cur is not None:
            cur["end"] = j
        list_end = j + 1
    return {"entries": entries, "list_end": list_end, "key_indent": key_ind,
            "entry_dash": entry_dash if entry_dash is not None else key_ind + 2}


def _eol(lines):
    for line in lines:
        if line.endswith("\r\n"):
            return "\r\n"
        if line.endswith("\n"):
            return "\n"
    return "\n"


def kibot_problems(lines, template):
    """Lista de (campo, tipo, detalle). tipo: falta, nombre, campo, sin_columnas."""
    block = find_bom_columns(lines)
    if block is None:
        return block, [(None, "sin_columnas", "")]
    problems = []
    for field in template["fields"]:
        want = template["columns"][field]
        exact = [e for e in block["entries"] if e["field"] == field]
        if exact:
            if not any(e["name"] == want for e in exact):
                problems.append((field, "nombre", exact[0]["name"] or ""))
            continue
        by_name = [e for e in block["entries"] if e["name"] == want]
        if by_name:
            problems.append((field, "campo", by_name[0]["field"] or ""))
        else:
            problems.append((field, "falta", ""))
    return block, problems


def kibot_apply_fix(lines, template):
    """Devuelve (líneas nuevas, lista de cambios en texto)."""
    block, problems = kibot_problems(lines, template)
    if block is None or not problems:
        return lines, []
    eol = _eol(lines)
    lines = list(lines)
    changes = []
    # Primero ediciones en sitio (no cambian el número de líneas salvo insertar name).
    inserts = []  # (indice, texto)
    for field, kind, detail in problems:
        want = template["columns"][field]
        if kind == "nombre":
            e = next(x for x in block["entries"] if x["field"] == field)
            if e["name_line"] is not None:
                lines[e["name_line"]] = re.sub(r"(name:\s*).*?(\r?\n)?$",
                                               lambda m: m.group(1) + want + (m.group(2) or ""),
                                               lines[e["name_line"]])
            else:
                pad = " " * (e["dash"] + 2)
                inserts.append((e["end"] + 1, "%sname: %s%s" % (pad, want, eol)))
            changes.append("KiBot: columna de %s ahora se llama %s" % (field, want))
        elif kind == "campo":
            e = next(x for x in block["entries"] if x["name"] == want)
            ln = e["field_line"]
            if ln is not None:
                lines[ln] = re.sub(r"(field:\s*).*?(\r?\n)?$",
                                   lambda m: m.group(1) + field + (m.group(2) or ""), lines[ln])
                changes.append("KiBot: la columna %s ahora lee el campo %s" % (want, field))
    adds = [(f, template["columns"][f]) for f, k, _ in problems if k == "falta"]
    pos = block["list_end"]
    if adds:
        text = ""
        pad = " " * block["entry_dash"]
        if pos > 0 and not lines[pos - 1].endswith(("\n", "\r")):
            lines[pos - 1] += eol
        for field, name in adds:
            text += "%s- field: %s%s%s  name: %s%s" % (pad, field, eol, pad, name, eol)
            changes.append("KiBot: columna %s agregada" % field)
        inserts.append((pos, text))
    for idx, text in sorted(inserts, key=lambda t: -t[0]):
        lines.insert(idx, text)
    return lines, changes


# ---------------------------------------------------------------------------
# Archivos .kicad_pro
# ---------------------------------------------------------------------------

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def version_value(text):
    try:
        return int(str(text).strip())
    except ValueError:
        return None


def pro_problems(data, template):
    """Lista de (clave, detalle)."""
    out = []
    names = []
    try:
        names = [f.get("name") for f in data["schematic"]["drawing"]["field_names"]]
    except (KeyError, TypeError, AttributeError):
        pass
    for f in template["fields"]:
        if f not in names:
            out.append(("campo", f))
    tv = data.get("text_variables") if isinstance(data, dict) else None
    tv = tv if isinstance(tv, dict) else {}
    ver = tv.get("EC_TEMPLATE_VERSION")
    if ver is None or str(ver).strip() == "":
        out.append(("version", "falta"))
    else:
        have, want = version_value(ver), version_value(template["version"])
        if have is None or want is None:
            if str(ver) != template["version"]:
                out.append(("version", str(ver)))
        elif have < want:
            out.append(("version", str(ver)))
    ptype = tv.get("EC_PROJECT_TYPE")
    if ptype not in PROJECT_TYPES:
        out.append(("tipo", "" if ptype is None else str(ptype)))
    return out


def pro_apply_fix(data, template, project_type):
    changes = []
    drawing = data.setdefault("schematic", {}).setdefault("drawing", {})
    if not isinstance(drawing.get("field_names"), list):
        drawing["field_names"] = []
    names = [f.get("name") for f in drawing["field_names"] if isinstance(f, dict)]
    for f in template["fields"]:
        if f not in names:
            drawing["field_names"].append({"name": f, "url": False, "visible": False})
            changes.append("campo %s agregado a las plantillas de campo" % f)
    if not isinstance(data.get("text_variables"), dict):
        data["text_variables"] = {}
    tv = data["text_variables"]
    if any(k == "version" for k, _ in pro_problems(data, template)):
        tv["EC_TEMPLATE_VERSION"] = template["version"]
        changes.append("EC_TEMPLATE_VERSION = %s" % template["version"])
    if project_type and tv.get("EC_PROJECT_TYPE") not in PROJECT_TYPES:
        tv["EC_PROJECT_TYPE"] = project_type
        changes.append("EC_PROJECT_TYPE = %s" % project_type)
    return changes


# ---------------------------------------------------------------------------
# Esquemáticos: tokenizador de S-expressions
# ---------------------------------------------------------------------------

class Atom(str):
    """Palabra sin comillas, para distinguirla de una cadena."""


_TOKEN_RE = re.compile(r'\(|\)|"((?:\\.|[^"\\])*)"|[^\s()"]+', re.S)


def tokenize(text):
    for m in _TOKEN_RE.finditer(text):
        tok = m.group(0)
        if tok == "(" or tok == ")":
            yield tok
        elif tok[0] == '"':
            yield m.group(1).replace('\\"', '"').replace("\\\\", "\\")
        else:
            yield Atom(tok)


def parse_sexpr(text):
    """Convierte el texto en listas anidadas. Devuelve la primera expresión."""
    stack = [[]]
    for tok in tokenize(text):
        if tok == "(" and type(tok) is str:
            new = []
            stack[-1].append(new)
            stack.append(new)
        elif tok == ")" and type(tok) is str:
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].append(tok)
    return stack[0][0] if stack[0] else []


def _children(node, head):
    for c in node:
        if isinstance(c, list) and c and c[0] == head:
            yield c


def _child_value(node, head):
    for c in _children(node, head):
        return str(c[1]) if len(c) > 1 else ""
    return None


def schematic_symbols(tree):
    """Símbolos colocados (nivel superior, fuera de lib_symbols)."""
    for sym in _children(tree, "symbol"):
        if any(isinstance(c, list) and c and c[0] == "lib_id" for c in sym):
            yield sym


def sheet_files(tree):
    out = []
    for sh in _children(tree, "sheet"):
        for prop in _children(sh, "property"):
            if len(prop) > 2 and prop[1] in ("Sheetfile", "Sheet file"):
                out.append(str(prop[2]))
    return out


def is_empty(value):
    return value is None or value.strip().upper() in EMPTY_VALUES


def _natural_key(text):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def _refs_summary(refs):
    refs = sorted(refs, key=_natural_key)
    shown = ", ".join(refs[:MAX_REFS_LISTED])
    rest = len(refs) - MAX_REFS_LISTED
    return shown + (" y %d más" % rest if rest > 0 else "")


def check_schematic_tree(tree, template):
    """Devuelve lista de issues (severidad, mensaje) para un esquemático."""
    issues = []
    alias_seen = {}
    without_supplier = []
    fields = template["fields"]
    for sym in schematic_symbols(tree):
        props = {}
        for p in _children(sym, "property"):
            if len(p) >= 3:
                props[str(p[1])] = str(p[2])
        ref = props.get("Reference", "?")
        lib_id = _child_value(sym, "lib_id") or ""
        if ref.startswith("#") or lib_id.startswith("power:"):
            continue
        if _child_value(sym, "dnp") == "yes":
            continue
        if _child_value(sym, "in_bom") == "no" or _child_value(sym, "exclude_from_bom") == "yes":
            continue
        for name in props:
            low = name.lower()
            target = ALIASES.get(low)
            if target is None:
                for f in fields:
                    if low == f.lower() and name != f:
                        target = f
            if target is not None:
                rec = alias_seen.setdefault(low, [name, target, 0])
                rec[2] += 1
        lcsc, manf = props.get(fields[0]), props.get("manf#")
        if is_empty(lcsc) and is_empty(manf):
            issues.append((ERROR, "%s (%s): sin LCSC# ni manf#; si no se compra (punto de prueba, contacto "
                                  "de cobre), márcalo «Excluir de la lista de materiales» en KiCad" % (ref, lib_id)))
        if not is_empty(lcsc):
            supplier = props.get("Proveedor")
            if is_empty(supplier):
                without_supplier.append(ref)
            elif supplier.strip().upper() not in LCSC_SUPPLIERS:
                issues.append((WARNING, '%s: tiene LCSC# con Proveedor "%s"; un distribuidor va en '
                                        "Proveedor_alt, con su número en manf#_alt" % (ref, supplier.strip())))
        has_mpn_alt = not is_empty(props.get("manf#_alt"))
        has_prov_alt = not is_empty(props.get("Proveedor_alt"))
        if has_mpn_alt != has_prov_alt:
            falta = "Proveedor_alt" if has_mpn_alt else "manf#_alt"
            issues.append((WARNING, "%s: tiene %s pero no %s" % (
                ref, "manf#_alt" if has_mpn_alt else "Proveedor_alt", falta)))
    issues.sort(key=lambda it: (it[0] != ERROR, _natural_key(it[1])))
    for name, target, count in alias_seen.values():
        issues.append((WARNING, 'usa el campo "%s" en lugar de "%s" en %d símbolo%s' % (
            name, target, count, "" if count == 1 else "s")))
    if without_supplier:
        # Agrupado: en un repo viejo pueden ser cientos y un aviso por símbolo taparía lo demás.
        count = len(without_supplier)
        issues.append((WARNING, "LCSC# sin Proveedor en %d símbolo%s: %s" % (
            count, "" if count == 1 else "s", _refs_summary(without_supplier))))
    return issues


def collect_schematics(pro_path):
    """Esquemático raíz y hojas que cuelgan de él. Devuelve (rutas, avisos)."""
    root = pro_path.with_suffix(".kicad_sch")
    found, warns = [], []
    if not root.is_file():
        return found, [(WARNING, "no hay esquemático raíz %s" % root.name)]
    queue, seen = [root], set()
    while queue:
        cur = queue.pop(0)
        key = cur.resolve()
        if key in seen:
            continue
        seen.add(key)
        found.append(cur)
        try:
            tree = parse_sexpr(cur.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            warns.append((cur, "no se pudo leer: %s" % exc))
            continue
        for rel in sheet_files(tree):
            child = (cur.parent / rel.replace("\\", "/"))
            if child.is_file():
                queue.append(child)
            else:
                warns.append((cur, "hoja %s no existe" % rel))
    return found, warns


# ---------------------------------------------------------------------------
# Revisión completa
# ---------------------------------------------------------------------------

def rel(repo, path):
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def run_checks(repo, template):
    """Devuelve lista de issues: dict(file, severity, message)."""
    issues = []

    def add(path_label, sev, msg):
        issues.append({"file": path_label, "severity": sev, "message": msg})

    kibot = repo / KIBOT_REL
    if not kibot.is_file():
        add(KIBOT_REL.as_posix(), ERROR, "no existe el archivo de KiBot")
    else:
        lines = kibot.read_text(encoding="utf-8").splitlines(keepends=True)
        block, problems = kibot_problems(lines, template)
        for field, kind, detail in problems:
            label = KIBOT_REL.as_posix()
            if kind == "sin_columnas":
                add(label, ERROR, "la salida %s no existe o no tiene columns" % KIBOT_OUTPUT)
            elif kind == "falta":
                add(label, ERROR, "%s: falta la columna del campo %s" % (KIBOT_OUTPUT, field))
            elif kind == "nombre":
                add(label, ERROR, '%s: la columna de %s se llama "%s", debe llamarse "%s"' % (
                    KIBOT_OUTPUT, field, detail, template["columns"][field]))
            elif kind == "campo":
                add(label, ERROR, '%s: la columna "%s" lee el campo "%s", debe leer "%s"' % (
                    KIBOT_OUTPUT, template["columns"][field], detail, field))

    hardware = repo / "hardware"
    pros = sorted(hardware.rglob("*.kicad_pro")) if hardware.is_dir() else []
    if not pros:
        add("hardware", ERROR, "no se encontró ningún .kicad_pro")
    checked = set()
    for pro in pros:
        label = rel(repo, pro)
        try:
            data = read_json(pro)
        except (OSError, ValueError) as exc:
            add(label, ERROR, "no se pudo leer el proyecto: %s" % exc)
            continue
        for kind, detail in pro_problems(data, template):
            if kind == "campo":
                add(label, ERROR, "falta el campo %s en las plantillas de campo" % detail)
            elif kind == "version":
                if detail == "falta":
                    add(label, ERROR, "falta EC_TEMPLATE_VERSION (la plantilla es la %s)" % template["version"])
                else:
                    add(label, ERROR, "EC_TEMPLATE_VERSION es %s, la plantilla es la %s" % (
                        detail, template["version"]))
            elif kind == "tipo":
                add(label, ERROR, "EC_PROJECT_TYPE está %s: el ingeniero debe elegir %s" % (
                    "vacío" if detail == "" else 'con el valor "%s"' % detail,
                    " o ".join(PROJECT_TYPES)))
        schs, warns = collect_schematics(pro)
        for item in warns:
            if isinstance(item[0], Path):
                add(rel(repo, item[0]), WARNING, item[1])
            else:
                add(label, item[0], item[1])
        for sch in schs:
            key = sch.resolve()
            if key in checked:
                continue
            checked.add(key)
            try:
                tree = parse_sexpr(sch.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
            for sev, msg in check_schematic_tree(tree, template):
                add(rel(repo, sch), sev, msg)
    return issues


def run_fix(repo, template, project_type):
    """Aplica los arreglos estructurales. Devuelve lista de (archivo, cambio)."""
    done = []
    kibot = repo / KIBOT_REL
    if kibot.is_file():
        with open(kibot, "r", encoding="utf-8", newline="") as fh:
            lines = fh.read().splitlines(keepends=True)
        new, changes = kibot_apply_fix(lines, template)
        if changes:
            with open(kibot, "w", encoding="utf-8", newline="") as fh:
                fh.write("".join(new))
            done += [(KIBOT_REL.as_posix(), c) for c in changes]
    hardware = repo / "hardware"
    for pro in sorted(hardware.rglob("*.kicad_pro")) if hardware.is_dir() else []:
        try:
            data = read_json(pro)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        changes = pro_apply_fix(data, template, project_type)
        if changes:
            write_json(pro, data)
            done += [(rel(repo, pro), c) for c in changes]
    return done


def format_text(issues, fixes):
    out = []
    if fixes:
        out.append("Cambios aplicados con --fix:")
        by = {}
        for f, c in fixes:
            by.setdefault(f, []).append(c)
        for f, cs in by.items():
            out.append("  %s" % f)
            out += ["    + %s" % c for c in cs]
        out.append("")
    by = {}
    for i in issues:
        by.setdefault(i["file"], []).append(i)
    for f, items in by.items():
        out.append(f)
        for i in items:
            out.append("  [%s] %s" % (i["severity"], i["message"]))
        out.append("")
    errors = sum(1 for i in issues if i["severity"] == ERROR)
    warns = sum(1 for i in issues if i["severity"] == WARNING)
    out.append("%d errores, %d avisos" % (errors, warns))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Revisa un repo de hardware contra la plantilla de Electronic Cats.")
    ap.add_argument("repo", help="ruta del repo a revisar")
    ap.add_argument("--fix", action="store_true", help="arregla lo estructural (KiBot y .kicad_pro)")
    ap.add_argument("--project-type", choices=PROJECT_TYPES, help="valor de EC_PROJECT_TYPE para --fix")
    ap.add_argument("--json", action="store_true", help="salida en JSON")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    repo = Path(args.repo)
    if not repo.is_dir():
        print("No existe la carpeta %s" % repo, file=sys.stderr)
        return 2
    template = load_template()
    fixes = run_fix(repo, template, args.project_type) if args.fix else []
    issues = run_checks(repo, template)
    errors = sum(1 for i in issues if i["severity"] == ERROR)
    if args.json:
        payload = list(issues) + [{"file": f, "severity": "cambio", "message": c} for f, c in fixes]
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(format_text(issues, fixes))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
