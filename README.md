# PLCnext Engineer Local

Complemento experimental de Codex para inspeccionar y editar copias de proyectos PLCnext Engineer `.pcwex` en Windows. Incluye un servidor MCP local y una CLI de Python sin dependencias externas. No requiere un PLC.

## Requisitos

- Windows, Python 3.10 o posterior y Codex CLI con soporte de plugins.
- Git para clonar el repositorio.
- PLCnext Engineer es opcional para abrir el proyecto y compilarlo. El formato probado corresponde a Engineer 2026.3.

## Instalar desde GitHub

Clona el repositorio y ejecuta el setup desde su carpeta.

~~~powershell
git clone https://github.com/PaladinDiego/plcnext-engineer-local.git plcnext-engineer-local
Set-Location plcnext-engineer-local
py -3 setup_codex.py --source https://github.com/PaladinDiego/plcnext-engineer-local.git
~~~

Si usas `python` en lugar de `py -3`, ejecuta el script con ese intérprete. El setup registra el marketplace, instala el complemento y escribe las rutas locales de Python y del servidor en la copia instalada por Codex. No modifica los proyectos PLCnext. Después abre un chat nuevo de Codex.

Para instalar desde una copia local, ejecuta `python setup_codex.py` sin `--source`. Al actualizar el complemento, vuelve a ejecutar el setup. Revisa antes cualquier instalación existente con el mismo identificador.

## Para agentes de IA

Comparte la URL y pide instalar el complemento. [AGENTS.md](AGENTS.md) contiene los pasos de diagnóstico, instalación y verificación.

## Herramientas

- `inspect_project` enumera hojas Ladder, nodos y tareas.
- `edit_project` crea un destino nuevo con operaciones `declare_bool`, `set_node`, `add_rung` y `set_task_interval`.
- `open_project` solicita abrir el archivo en Engineer. Busca el ejecutable en las carpetas habituales de Windows. Para otra ubicación, define `PLCNEXT_ENGINEER_EXE` en el entorno desde el que se inicia Codex.

También puedes usar la CLI desde la raíz del repositorio.

~~~powershell
py -3 plugin/scripts/plcnext.py inspect proyecto.pcwex
py -3 plugin/scripts/plcnext.py edit origen.pcwex copia.pcwex '@operaciones.json'
py -3 plugin/scripts/plcnext.py open copia.pcwex
py -3 -m unittest discover -s tests
~~~

Las operaciones usan los identificadores devueltos por `inspect`. `add_rung` necesita una red simple existente y variables BOOL declaradas. La edición directa de XML dentro de `.pcwex` es experimental. Trabaja con copias y verifica el resultado mediante Project > Rebuild en Engineer. El complemento no compila ni descarga al controlador. Las pruebas sintéticas comprueban el código y el protocolo, sin certificar la compilación de un proyecto real.

## Desinstalar

~~~powershell
codex plugin remove plcnext-engineer-local@plcnext-engineer-market
codex plugin marketplace remove plcnext-engineer-market
~~~

Los comandos modifican el perfil local de Codex. Conserva o elimina tu clon según prefieras.

## Publicación

El repositorio contiene código propio y pruebas sintéticas. Antes de publicar, revisa el contenido y consulta la licencia MIT en `LICENSE`. No incluyas proyectos de clientes, plantillas del fabricante, credenciales ni registros. PLCnext y Engineer pertenecen a sus respectivos titulares.
