"""Experimental PLCnext Engineer project editing. Never overwrites a project."""
import argparse
import os
import platform
import json
import re
import sys
import subprocess
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")
LIMIT = 512 * 1024 * 1024

def load(path):
    p = Path(path)
    if p.suffix.lower() != ".pcwex":
        raise ValueError("Se requiere un proyecto .pcwex de la versión clásica")
    with zipfile.ZipFile(p) as z:
        infos = z.infolist()
        if sum(i.file_size for i in infos) > LIMIT:
            raise ValueError("Proyecto demasiado grande")
        if len({i.filename for i in infos}) != len(infos):
            raise ValueError("Entradas duplicadas")
        files = {i.filename: z.read(i) for i in infos}
    if "_properties/Extended.xml" not in files or b"<Type>Project</Type>" not in files["_properties/Extended.xml"]:
        raise ValueError("El archivo no es un proyecto PLCnext")
    return infos, files

def text(data):
    return data.decode("utf-8-sig")

def sheets(files):
    return sorted(n for n in files if n.startswith("PROJECT/Logical%20Elements/") and n.endswith((".ld", ".nold")))

def inspect(path):
    _, files = load(path)
    result = []
    for name in sheets(files):
        root = ET.fromstring(files[name])
        nodes = []
        for node in root.findall("./LD/*"):
            if node.tag in ("contact", "coil"):
                nodes.append({"id": node.get("localId"), "kind": node.tag,
                              "variable": node.findtext("variable"),
                              "negated": node.get("negated") == "true"})
        result.append({"sheet": name, "nodes": nodes})
    tasks = []
    for name, data in files.items():
        if name.endswith("/EsmConfiguration.esmc"):
            for t in ET.fromstring(data).findall("./Tasks/Task"):
                tasks.append({"name": t.get("name"), "interval_ns": t.get("intervalTime"),
                              "watchdog_ns": t.get("watchdogTime")})
    return {"sheets": result, "tasks": tasks}

def identifier(s):
    if not isinstance(s, str) or not IDENT.fullmatch(s):
        raise ValueError("Identificador IEC inválido")
    return s

def replace_once(pattern, fn, value):
    value, n = re.subn(pattern, fn, value, flags=re.S)
    if n != 1:
        raise ValueError("Se esperaba exactamente un elemento")
    return value


def add_rung(data, contact, coil, declarations):
    """Clone an existing single-contact rung below the current networks."""
    for name in (contact, coil):
        identifier(name)
        if not re.search(r"\b" + re.escape(name) + r"\b\s*(?:AT\b[^:]*:|:)\s*BOOL\b", declarations, re.I):
            raise ValueError("Las variables BOOL deben estar declaradas")
    root = ET.fromstring(data)
    ld = root.find("LD")
    if ld is None:
        raise ValueError("Hoja Ladder inválida")
    groups = {}
    for node in ld:
        oi = node.find("./addData/data/objectInformation")
        if oi is not None and oi.get("networkId"):
            groups.setdefault(oi.get("networkId"), []).append(node)
    chosen = None
    for group in groups.values():
        if sorted(n.tag for n in group) == sorted(["contact", "coil", "leftPowerRail", "rightPowerRail"]):
            ids = {n.get("localId") for n in group}
            if all(c.get("refLocalId") in ids for n in group for c in n.findall(".//connection")):
                chosen = group; break
    if chosen is None:
        raise ValueError("Se requiere una red simple de contacto y bobina como modelo")
    import copy
    clones = [copy.deepcopy(n) for n in chosen]
    all_ids = [int(v) for n in ld.iter() for k,v in n.attrib.items()
               if k in ("localId", "refLocalId", "formalParameter") and v.isdigit()]
    next_id = max(all_ids, default=0) + 1
    old_ids = {v for n in clones for x in n.iter() for k,v in x.attrib.items()
               if k == "localId" and v.isdigit()}
    mapping = {v: str(next_id+i) for i,v in enumerate(sorted(old_ids, key=int))}
    network_ids = [int(v) for n in ld.iter() for k,v in n.attrib.items()
                   if k in ("networkId", "parentNetworkId") and v.isdigit()]
    nid = str(max(network_ids, default=0) + 1)
    max_y = max((int(p.get("y", "0")) for p in ld.findall(".//position") if p.get("y", "").isdigit()), default=0)
    min_y = min((int(p.get("y", "0")) for n in clones for p in n.findall(".//position") if p.get("y", "").isdigit()), default=0)
    offset = max_y + 16 - min_y
    order = max((int(v) for n in ld.iter() for k,v in n.attrib.items()
                 if k in ("executionOrderId", "executionOrder") and v.isdigit()), default=0) + 1
    for i,n in enumerate(clones):
        for x in n.iter():
            for k,v in list(x.attrib.items()):
                if k in ("localId", "refLocalId", "formalParameter") and v in mapping:
                    x.set(k, mapping[v])
                elif k in ("networkId", "parentNetworkId"):
                    x.set(k, nid)
                elif k in ("executionOrderId", "executionOrder") and v.isdigit():
                    x.set(k, str(order + int(v)))
            if x.tag == "position" and x.get("y", "").isdigit():
                x.set("y", str(int(x.get("y")) + offset))
        if n.tag in ("contact", "coil"):
            n.find("variable").text = contact if n.tag == "contact" else coil
            n.attrib.pop("negated", None)
            n.attrib.pop("storage", None)
            n.attrib.pop("edge", None)
    fragment = "".join(ET.tostring(n, encoding="unicode") for n in clones)
    pos = data.find("</LD>")
    if pos < 0:
        raise ValueError("Cierre LD inexistente")
    updated = data[:pos] + fragment + data[pos:]
    ET.fromstring(updated)
    return updated
def edit(src, dst, operations):
    infos, files = load(src)
    if not isinstance(operations, list) or not operations:
        raise ValueError("Se requiere una lista de operaciones")
    for op in operations:
        kind = op.get("action")
        if kind in ("set_node", "declare_bool", "add_rung"):
            sheet = op.get("sheet")
            if sheet not in sheets(files):
                raise ValueError("Hoja Ladder inexistente")
            if kind == "add_rung":
                varfile = sheet.rsplit("/", 1)[0] + "/Variables.var"
                files[sheet] = add_rung(text(files[sheet]), op.get("contact"), op.get("coil"), text(files.get(varfile, b""))).encode("utf-8")
                continue
            if kind == "declare_bool":
                varfile = sheet.rsplit("/", 1)[0] + "/Variables.var"
                if varfile not in files:
                    raise ValueError("La hoja no tiene declaración local compatible")
                data = text(files[varfile])
                name = identifier(op.get("name"))
                if re.search(r"\b" + re.escape(name) + r"\b\s*(?:AT\b|:)", data, re.I):
                    raise ValueError("La variable ya existe")
                data += "\r\nVAR\r\n    " + name + " : BOOL {Id('" + str(uuid.uuid4()) + "')};\r\nEND_VAR\r\n"
                files[varfile] = data.encode("utf-8")
                continue
            nodeid = str(op.get("id"))
            if not nodeid.isdigit():
                raise ValueError("ID inválido")
            name = identifier(op.get("variable"))
            varfile = sheet.rsplit("/", 1)[0] + "/Variables.var"
            declarations = text(files.get(varfile, b""))
            if not re.search(r"\b" + re.escape(name) + r"\b\s*(?:AT\b[^:]*:|:)\s*BOOL\b", declarations, re.I):
                raise ValueError("La variable BOOL debe estar declarada en la hoja")
            data = text(files[sheet])
            pattern = r'<(contact|coil)\b(?=[^>]*\blocalId="' + nodeid + r'")[^>]*>.*?</\1>'
            def change(m):
                node = replace_once(r"<variable>[^<]*</variable>", lambda _: "<variable>" + name + "</variable>", m.group())
                if "negated" in op:
                    if not isinstance(op["negated"], bool):
                        raise ValueError("negated debe ser booleano")
                    head, rest = node.split(">", 1)
                    head = re.sub(r'\s+negated="[^"]*"', "", head)
                    if op["negated"]:
                        head += ' negated="true"'
                    node = head + ">" + rest
                return node
            data = replace_once(pattern, change, data)
            ET.fromstring(data)
            files[sheet] = data.encode("utf-8")
        elif kind == "set_task_interval":
            name = identifier(op.get("name"))
            ms = op.get("milliseconds")
            if type(ms) is not int or ms < 1:
                raise ValueError("Intervalo inválido")
            candidates = [n for n in files if n.endswith("/EsmConfiguration.esmc")]
            if len(candidates) != 1:
                raise ValueError("Configuración de tareas ambigua")
            key = candidates[0]
            data = text(files[key])
            pattern = r'<Task\b(?=[^>]*\bname="' + re.escape(name) + r'")[^>]*>'
            def change_task(m):
                head = m.group()
                if 'taskType="CyclicTask"' not in head:
                    raise ValueError("La tarea no es cíclica")
                wd = re.search(r'\bwatchdogTime="(\d+)"', head)
                if wd and ms * 1000000 >= int(wd.group(1)):
                    raise ValueError("El intervalo alcanza o supera el watchdog")
                return replace_once(r'\bintervalTime="\d+"', lambda _: 'intervalTime="' + str(ms * 1000000) + '"', head)
            data = replace_once(pattern, change_task, data)
            ET.fromstring(data)
            files[key] = data.encode("utf-8")
        else:
            raise ValueError("Operación desconocida")
    dst = Path(dst)
    if dst.suffix.lower() != ".pcwex":
        raise ValueError("Destino debe terminar en .pcwex")
    with zipfile.ZipFile(dst, "x") as out:
        for info in infos:
            out.writestr(info, files[info.filename])
    return {"output": str(dst.resolve()), "operations": len(operations),
            "compiled": False}

def find_engineer():
    """Locate Engineer on Windows. An explicit path takes precedence."""
    if platform.system() != "Windows":
        raise ValueError("Abrir Engineer requiere Windows")
    override = os.environ.get("PLCNEXT_ENGINEER_EXE")
    if override:
        exe = Path(override).expanduser()
        if not exe.is_file():
            raise ValueError("PLCNEXT_ENGINEER_EXE no apunta a un archivo existente")
        return exe
    candidates = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(key)
        if base:
            candidates.extend((Path(base) / "PHOENIX CONTACT").glob("PLCnext Engineer*/PLCNENG64.exe"))
    if not candidates:
        raise ValueError("Engineer no encontrado. Configure PLCNEXT_ENGINEER_EXE con la ruta del ejecutable")
    def version_key(path):
        return tuple(int(n) for n in re.findall(r"\d+", path.parent.name))
    return max(candidates, key=version_key)

def open_project(path):
    p = Path(path).resolve()
    load(p)
    exe = find_engineer()
    process = subprocess.Popen([str(exe), str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"requested": str(p), "launcher_pid": process.pid, "opened_verified": False}
def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("inspect"); p.add_argument("project")
    p = sub.add_parser("edit"); p.add_argument("project"); p.add_argument("destination"); p.add_argument("operations", help="JSON o @archivo")
    p = sub.add_parser("open"); p.add_argument("project")
    sub.add_parser("serve")
    a = parser.parse_args()
    if a.command == "serve":
        serve(); return
    try:
        if a.command == "open":
            result = open_project(a.project)
        elif a.command == "inspect":
            result = inspect(a.project)
        else:
            ops = Path(a.operations[1:]).read_text(encoding="utf-8-sig") if a.operations.startswith("@") else a.operations
            result = edit(a.project, a.destination, json.loads(ops))
        print(json.dumps(result, ensure_ascii=True))
    except (OSError, ValueError, KeyError, ET.ParseError, zipfile.BadZipFile) as e:
        print(str(e), file=sys.stderr); sys.exit(1)

def serve():
    for line in sys.stdin:
        request = None
        try:
            request = json.loads(line)
            method = request.get("method")
            if "id" not in request:
                continue
            if method == "initialize":
                version = request.get("params", {}).get("protocolVersion", "2024-11-05")
                result = {"protocolVersion": version, "capabilities": {"tools": {}},
                          "serverInfo": {"name": "plcnext-engineer-local", "version": "0.2.0"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [
                    {"name": "open_project", "description": "Solicita abrir un proyecto local en Engineer instalado en Windows.",
                     "inputSchema": {"type": "object", "properties": {"project": {"type": "string"}}, "required": ["project"]}},
                    {"name": "inspect_project", "description": "Inspecciona hojas Ladder y tareas de una copia .pcwex.",
                     "inputSchema": {"type": "object", "properties": {"project": {"type": "string"}}, "required": ["project"]}},
                    {"name": "edit_project", "description": "Crea una copia editada. Acciones set_node, declare_bool, add_rung, set_task_interval. No compila.",
                     "inputSchema": {"type": "object", "properties": {"project": {"type": "string"},
                     "destination": {"type": "string"}, "operations": {"type": "array", "items": {"type": "object"}}},
                     "required": ["project", "destination", "operations"]}}]}
            elif method == "tools/call":
                params = request.get("params", {})
                args = params.get("arguments", {})
                try:
                    if params.get("name") == "open_project":
                        value = open_project(args["project"])
                    elif params.get("name") == "inspect_project":
                        value = inspect(args["project"])
                    elif params.get("name") == "edit_project":
                        value = edit(args["project"], args["destination"], args["operations"])
                    else:
                        raise ValueError("Herramienta desconocida")
                    result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=True)}]}
                except (OSError, ValueError, KeyError, ET.ParseError, zipfile.BadZipFile) as e:
                    result = {"isError": True, "content": [{"type": "text", "text": str(e)}]}
            else:
                print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "error": {"code": -32601, "message": "Method not found"}}), flush=True)
                continue
            print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
        except (ValueError, KeyError, TypeError) as e:
            print(json.dumps({"jsonrpc": "2.0", "id": request.get("id") if isinstance(request, dict) else None,
                              "error": {"code": -32600, "message": str(e)}}), flush=True)

if __name__ == "__main__":
    main()
