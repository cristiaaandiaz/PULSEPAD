# PulsePad

[![Release](https://img.shields.io/github/v/release/cristiaaandiaz/PULSEPAD?style=flat-square)](https://github.com/cristiaaandiaz/PULSEPAD/releases/latest)
[![Licencia MIT](https://img.shields.io/github/license/cristiaaandiaz/PULSEPAD?style=flat-square)](LICENSE)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows11&logoColor=white)](#descargar)

Monitor de **DualShock 4 / DualSense** para Windows, con interfaz oscura tipo HUD,
lectura **real** de batería y ajustes para reducir el input lag.

![ventana](docs/preview.png)

## Descargar

No hace falta instalar Python: baja el ejecutable desde
**[Releases → PulsePad.exe](https://github.com/cristiaaandiaz/PULSEPAD/releases/latest)**.

El binario no está firmado, así que la primera vez Windows puede avisar de
"aplicación desconocida": **Más información → Ejecutar de todas formas**.

## Qué hace

- **Conexión en vivo**: detecta el mando por USB o Bluetooth, avisa si se desconecta
  y lo vuelve a enganchar solo cuando lo enciendes.
- **Batería real**: lee el informe HID del mando y muestra el nivel en pasos de 10 %
  (el DS4 reporta `0-10`), más el estado *cargando / completa / descargando*.
  La barra central es un medidor animado con brillo.
- **Latencia de enlace**: mide el tiempo real entre informes del control (Hz, ms y
  jitter). Es la métrica que de verdad dice cómo va tu enlace, no una estimación.
- **Telemetría en vivo**: sticks, gatillos L2/R2 analógicos, botones △ ○ □ ✕,
  L1/R1, share/options/PS/touchpad.
- **Ajustes de input lag** que sí funcionan en Windows (ver abajo).
- **Modo demo** para ver la interfaz sin mando: `run.bat --demo`.

## Cómo ejecutarlo

```bat
run.bat
```

La ventana no tiene marco: **arrástrala desde la barra superior** (el título) y
redimensiónala arrastrando los bordes o las esquinas.

La primera vez crea `.venv` e instala las dependencias (PySide6, pygame-ce, hidapi).
También puedes usar Python directamente:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

### Compilar a un único .exe

```bat
build_exe.bat
```

Genera `dist\PulsePad.exe` (un solo archivo, sin instalar Python).

### Diagnóstico

```bat
run.bat --check
```

Muestra qué ve SDL, qué interfaces HID de Sony existen, a qué frecuencia llegan los
informes y qué batería se está leyendo. Es lo primero que hay que mirar si algo no
aparece.

## Ajustes para reducir input lag

Todos se aplican al instante y son **reversibles** (se guardan en
`%LOCALAPPDATA%\PulsePad\config.json`).

| Ajuste | Qué hace | Efecto real |
|---|---|---|
| **Prioridad del proceso** | Pone el proceso en `HIGH_PRIORITY_CLASS` y el hilo de sondeo en prioridad alta, y fija el temporizador de Windows a 1 ms (`timeBeginPeriod`) | Menos jitter: Windows no deja el hilo de lectura sin CPU ni redondea los `sleep` a 15,6 ms |
| **Sondeo de enlace máximo** | Sondea el enlace cada ~2,5 ms (hasta ~400 Hz); en modo normal, cada ~5 ms (~200 Hz) | El modo normal mantiene una respuesta fluida con menos actividad; el máximo opcional reduce la espera por informes |
| **Desactivar Game DVR** | Escribe en `HKCU` las claves de grabación en segundo plano y Game Bar | Quita captura de fondo que añade latencia de fotograma |
| **Plan de energía: alto rendimiento** | Lanza `powercfg /setactive SCHEME_MIN` con UAC | Evita el ahorro de energía de CPU |

Nada de esto requiere administrador salvo el plan de energía (UAC).

### Lo que de verdad baja la latencia (y la app no puede cambiar sola)

- **Cable USB en vez de Bluetooth.** El DS4 sondea a ~250 Hz por USB (4 ms) y por
  Bluetooth suele ir a 8-12 ms. La app mide y te enseña ese número.
- **Cierra Steam Input / DS4Windows** si no los usas: añaden un salto extra entre el
  mando y el juego.
- **En el juego**: VSync off, pantalla completa exclusiva, y si existe, "NVIDIA
  Reflex" o "Low Latency Mode".

## Cómo lee la batería

| Mando | Informe | Byte de estado |
|---|---|---|
| DualShock 4 USB (`0x01`) | 64 B | 30 |
| DualShock 4 Bluetooth (`0x11`) | 78 B | 32 |
| DualSense USB (`0x01`) | 64 B | 53 |
| DualSense Bluetooth (`0x31`) | 78 B | 54 |

Nibble bajo = nivel `0-10` (×10 = porcentaje). Nibble alto = estado:
`0` descargando, `1` cargando, `2` completa.

Si hidapi no puede abrir el dispositivo (por ejemplo, porque otro programa lo tiene
en exclusiva), la app cae al nivel que reporta SDL y lo marca como **ESTIMADO**.

## Estructura

```
main.py              arranque, icono y modos --demo / --check
app/theme.py         paleta y tipografías
app/winapi.py        prioridad, temporizador, Game DVR, plan de energía
app/controller.py    hilo de lectura: SDL (estado) + hidapi (batería y tiempos)
app/widgets.py       medidor, sparkline, switches, visualizador del mando
app/window.py        ventana y cableado de los ajustes
app/diagnose.py      modo --check
tools/make_icon.py   genera icon.ico
```

## Problemas conocidos

- Si el mando está **apagado**, Windows lo muestra como dispositivo emparejado pero
  no expone HID: la app dirá *SIN SEÑAL* hasta que lo enciendas.
- Algunos mandos clonados usan otro PID: la app los detecta igualmente, pero la
  batería puede quedarse en **ESTIMADO**.
- Con Bluetooth, el primer informe completo puede tardar un segundo: la app le pide
  al DS4 los informes extendidos (lo mismo que hace SDL).

## Licencia

MIT. Puedes usarlo, modificarlo y redistribuirlo manteniendo el aviso de copyright.

