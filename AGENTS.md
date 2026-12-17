# Instalación para agentes de Codex

Este repositorio distribuye PLCnext Engineer Local para Windows. Si el usuario proporciona su URL y pide instalarlo:

1. Comprueba Windows, Git, Codex CLI y Python 3.10 o posterior. Usa `py -3 --version` o `python --version` para localizar Python. Si falta un requisito, informa cuál y solicita autorización antes de instalar software adicional.
2. Clona la URL en una carpeta elegida por el usuario o en una carpeta de trabajo nueva. No sobrescribas carpetas existentes.
3. Desde la copia, ejecuta `python setup_codex.py --source <URL>` con el Python detectado. Si el comando disponible es `py -3`, úsalo en lugar de `python`. El setup registra el marketplace y configura la copia instalada del MCP.
4. Comprueba `codex plugin list --json` y verifica que el complemento esté habilitado. Ejecuta `python -m unittest discover -s tests` desde el repositorio. Para confirmar MCP en Codex, abre una sesión nueva y solicita `inspect_project` sobre un proyecto autorizado, o prueba el servidor con el fixture sintético de las pruebas.
5. Informa el resultado y los requisitos pendientes. Si el host mantiene una sesión anterior, indica que se reinicie Codex o se abra un chat nuevo. Tras actualizar el complemento, vuelve a ejecutar el setup.

El setup modifica la configuración de complementos del perfil de Codex. Revisa si ya existe un marketplace o complemento con el mismo identificador antes de reemplazarlo. No edites proyectos del usuario durante la instalación. No conectes ni descargues a un PLC. No publiques ni hagas push sin autorización.

Engineer es opcional para inspeccionar y editar archivos. Para abrirlo, el servidor busca una instalación de Windows. Se puede definir `PLCNEXT_ENGINEER_EXE` con la ruta local del ejecutable si está instalado en otra ubicación.
