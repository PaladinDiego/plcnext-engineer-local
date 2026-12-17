"""Install the Codex plugin and configure its local MCP server on Windows."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGIN = "plcnext-engineer-local@plcnext-engineer-market"


def run_codex(*args):
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("Codex CLI no está disponible en PATH.")
    result = subprocess.run([exe, *args], text=True, encoding="utf-8", capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Falló Codex CLI.")
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(ROOT), help="URL Git del marketplace o carpeta del repositorio")
    args = parser.parse_args()
    if os.name != "nt" or sys.version_info < (3, 10):
        raise RuntimeError("Se requiere Windows y Python 3.10 o posterior.")
    def source_key(value):
        value = str(value).removeprefix("\\\\?\\").rstrip("/\\")
        if "://" in value:
            return value.removesuffix(".git").lower()
        return os.path.normcase(os.path.abspath(value))

    previous = run_codex("plugin", "list", "--json").get("installed", [])
    for item in previous:
        if item.get("pluginId") == PLUGIN:
            origin = item.get("marketplaceSource", {}).get("source", "")
            if source_key(origin) != source_key(args.source):
                raise RuntimeError("Ya existe el complemento con otro origen. Revise la instalación antes de reemplazarla.")
    market = run_codex("plugin", "marketplace", "add", args.source, "--json")
    if market.get("marketplaceName") != "plcnext-engineer-market":
        raise RuntimeError("El marketplace no coincide con el esperado.")
    installed = run_codex("plugin", "add", PLUGIN, "--json")
    folder = Path(installed["installedPath"]).resolve()
    script = folder / "scripts" / "plcnext.py"
    config = folder / ".mcp.json"
    if not script.is_file() or not config.is_file():
        raise RuntimeError("La instalación no contiene los archivos esperados.")
    data = {"mcpServers": {"plcnext-engineer": {
        "command": sys.executable, "args": [str(script), "serve"]}}}
    temporary = config.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(config)
    print("Complemento instalado y MCP configurado. Abra un chat nuevo de Codex.")
    print("Si actualiza el complemento, ejecute de nuevo setup_codex.py.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        print("Setup: " + str(exc), file=sys.stderr)
        sys.exit(1)
