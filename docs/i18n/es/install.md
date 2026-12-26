# Instalar localdive

Traducción de la [guía de instalación en inglés](../../install.md).

localdive es compatible con Windows, macOS y Linux. Requiere Python 3.11 o una versión posterior. Los perfiles predeterminados también necesitan que [Ollama](https://ollama.com) esté ejecutándose en la misma máquina.

## Instalación

### Cualquier sistema operativo con npm

Es la forma más fácil de empezar en cualquier sistema operativo. Necesitas Node.js 18 o una versión posterior y tener uv o pipx en `PATH`.

```sh
npx localdive
npm install -g localdive
```

### macOS y Linux

```sh
brew install eschatialabs/tap/localdive
```

### Windows

```powershell
scoop bucket add eschatialabs https://github.com/EschatiaLabs/scoop-bucket
scoop install localdive
```

### Cualquier sistema operativo con uv

```sh
uv tool install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

### Cualquier sistema operativo con pipx

```sh
pipx install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

El iniciador de npm ejecuta el wheel fijado de la versión publicada en GitHub con el extra `all`.

El extra `all` incluye el overlay de PySide6, el soporte de voz con sherpa-onnx, sounddevice y los frameworks de cada plataforma. El paquete base incluye la CLI, el servidor MCP, los clientes de entornos de ejecución locales, la captura de pantalla, las acciones y el bucle del agente.

## Actualización

Comprueba la versión instalada con:

```sh
localdive --version
```

### Cualquier sistema operativo con npm

```sh
npm update -g localdive
```

O bien, para una ejecución puntual de la última versión:

```sh
npx localdive@latest
```

### macOS y Linux con Homebrew

```sh
brew update
brew upgrade localdive
```

### Windows con Scoop

```powershell
scoop update localdive
```

### Cualquier sistema operativo con uv

```sh
uv tool upgrade localdive
```

### Cualquier sistema operativo con pipx

Cuando localdive se instaló desde una URL de git, `pipx upgrade` no busca un commit más reciente. Vuelve a instalarlo con el mismo comando, o instálalo por nombre de paquete si quieres actualizarlo más adelante desde el índice:

```sh
pipx install --force "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

Si lo instalaste desde PyPI en su lugar:

```sh
pipx upgrade localdive
```

## Desinstalación

### Cualquier sistema operativo con npm

```sh
npm uninstall -g localdive
```

### macOS y Linux con Homebrew

```sh
brew uninstall localdive
```

### Windows con Scoop

```powershell
scoop uninstall localdive
```

### Cualquier sistema operativo con uv

```sh
uv tool uninstall localdive
```

### Cualquier sistema operativo con pipx

```sh
pipx uninstall localdive
```

Desinstalar la herramienta puede dejar tus archivos locales en el equipo. Si también quieres eliminarlos, revisa el directorio de configuración de usuario para `config.toml`, el directorio de datos de usuario para `actions.jsonl` (el registro de acciones predeterminado) y la caché de platformdirs en `localdive/models` para los modelos de voz descargados. Ejecuta `localdive config path` **antes de desinstalar** para encontrar la ubicación exacta de la configuración en tu sistema. Consulta [Archivos locales](../../architecture.md#local-files) para ver qué contiene cada directorio. Elimina solo los archivos que ya no necesites.

## Configurar modelos

Inicia Ollama. Después, deja que localdive analice tu ordenador y elija un perfil:

```sh
localdive setup
```

Este comando no modifica nada. Muestra el perfil que se ajusta a tu memoria y los modelos que faltan. El siguiente comando los descarga, guarda el perfil y comprueba todos los componentes de localdive:

```sh
localdive setup --yes
```

Si una descarga se interrumpe, continúa donde se detuvo al volver a ejecutar el comando. Tus atajos de teclado y el resto de ajustes se conservan. Los modelos de voz van aparte, porque también puedes escribir:

```sh
localdive models pull voice
```

También puedes elegir otro perfil por tu cuenta:

```sh
localdive models list
localdive models pull balanced
```

Inicia localdive una vez. Permanece ejecutándose en segundo plano y sigue escuchando. Puedes silenciarlo en cualquier momento. Activa el arranque al iniciar sesión si quieres que esté listo tras un reinicio:

```sh
localdive up
localdive autostart enable
```

## Permisos en macOS

macOS concede los permisos a la aplicación que inicia localdive: Terminal o iTerm cuando escribes el comando, o tu agente o cliente MCP cuando inicia el servidor. `localdive doctor` indica el nombre de esa aplicación. Cada aplicación necesita sus propios permisos, así que un resultado correcto de doctor en Terminal no cubre a un cliente MCP.

1. **Ajustes del Sistema > Privacidad y seguridad > Grabación de pantalla y audio del sistema** permite que localdive vea la pantalla. En macOS 13 y versiones anteriores se llama **Grabación de pantalla**.
2. **Ajustes del Sistema > Privacidad y seguridad > Accesibilidad** permite que localdive controle el puntero, el teclado y los atajos globales.
3. **Ajustes del Sistema > Privacidad y seguridad > Micrófono** permite que localdive grabe solicitudes habladas. Puedes omitir este permiso si solo vas a usar texto.

Cierra y vuelve a abrir esa aplicación después de hacer un cambio. Luego ejecuta `localdive doctor`, y `localdive doctor --voice` para comprobar el micrófono.

## Permisos en Windows y aplicaciones con privilegios elevados

Usa una ventana de PowerShell estándar para el trabajo habitual. Windows bloquea la entrada dirigida a una aplicación con privilegios elevados desde un proceso con permisos estándar. Si la aplicación de destino se ejecuta como administrador, inicia localdive también desde una ventana de PowerShell con privilegios elevados.

`localdive doctor` muestra una nota `Windows input` cuando localdive se ejecuta con permisos estándar. Ejecútalo con privilegios elevados solo cuando la aplicación de destino lo necesite.

## Sesiones gráficas en Linux

X11 es totalmente compatible. Asegúrate de que `DISPLAY` esté definido y ejecuta localdive dentro de la sesión gráfica.

Wayland tiene límites de entrada y captura en esta versión. Usa una sesión X11 o XWayland. `localdive doctor` muestra una nota `Display` en una sesión de Wayland. Los backends nativos para portal y ydotool están previstos en [ROADMAP.md](../../../ROADMAP.md).

En una máquina sin entorno gráfico, el diagnóstico muestra `No display detected`. Instala y configura una sesión de escritorio antes de usar las herramientas de pantalla o entrada.

## Próximos pasos

- Prueba `localdive do "Open https://github.com/EschatiaLabs/localdive in my browser"`.
- Lee [modelos](../../models.md) para elegir etiquetas adecuadas para tu hardware.
- Revisa [seguridad](../../safety.md) antes de permitir acciones autónomas.
- Consulta [solución de problemas](../../troubleshooting.md) cuando el diagnóstico indique `FIX`.
