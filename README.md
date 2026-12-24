# MagicboARd: Entorno de Realidad Aumentada Espacial para el Desarrollo de Juegos Sociales de Niños de Preescolar

MagicboARd es un entorno interactivo diseñado para fomentar habilidades cognitivas, motrices y sociales en niños de preescolar mediante juegos colaborativos y educativos, utilizando tecnología de realidad aumentada espacial. Este entorno combina hardware como Kinect y un videobeam con un software que permite la detección, proyección y manipulación de elementos interactivos.

---

## **Librería `magicboard`**

`magicboard` separa lo común de la mesa (cámara, calibración, toques, piezas, proyección y sonido) de las reglas de cada juego. Requiere Python 3.10 o superior.

> **Estado:** la librería está probada con el simulador, pero **todavía no con un Kinect**.
>
> Los siete juegos ya la usan. `main.py`, `calibrate_area.py`, `rgb_display.py` y `requirements.txt` son la versión original de la tesis.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m games --sim
```

Se abre el menú; toca un juego para entrar y pulsa `q` para volver. También puedes abrir uno solo, por ejemplo `python games/piano.py --sim`.

`--sim` usa una mesa simulada, sin Kinect ni proyector:

| Control | Acción |
|---|---|
| Clic izquierdo | Tocar la mesa |
| Clic derecho | Levantar y mover una pieza |
| Rueda pulsada | Apoyar una mano |
| `x` | Quitar o devolver las piezas |
| `q` o Esc | Salir |

| Juego | Archivo | Cómo se usa |
|---|---|---|
| Piano | `piano.py` | `c` captura las piezas; retíralas y pulsa `r` para tocar |
| La Vieja | `la_vieja.py` | Coloca piezas en el tablero, por turnos |
| Memoria | `memoria.py` | `c` reparte; levanta dos piezas para buscar parejas |
| Clasificación | `clasificacion.py` | Elige las opciones tocando; `v` verifica y `h` oculta los óvalos |
| Manos | `manos.py` | Toca un color y pinta |
| Avatares | `avatares.py` | Elige un dibujo y coloréalo; `s` lo guarda, con el nombre y el grupo escritos en la consola |
| Simón Dice | `simon.py` | Elige dos avatares del mismo grupo; cada jugador usa su lado |

### Crea tu primer juego

```python
from magicboard import Board, Game

class Huellas(Game):
    def on_start(self):
        self.puntos = []

    def on_touch_down(self, touch):
        self.puntos.append((touch.x, touch.y))

    def draw(self, canvas):
        for punto in self.puntos:
            canvas.circle(punto, 20, (0, 255, 255))

Board.simulated().run(Huellas())
```

Para usar la mesa real, cambia la última línea por `Board.from_config("config/mesa.json").run(Huellas())`.

| Método de `Game` | Cuándo se llama |
|---|---|
| `on_start`, `on_stop` | Al empezar y al terminar |
| `on_touch_down`, `on_touch_move`, `on_touch_up` | Durante un toque; `touch.id` no cambia mientras dura |
| `on_piece_placed`, `on_piece_removed` | Al poner o retirar piezas, si `track_pieces = True`; llegan cuando la mesa queda quieta y sin manos |
| `on_key` | Al pulsar una tecla |
| `update(dt)`, `draw(canvas)` | En cada frame; el lienzo llega limpio |

Desde un juego, `self.board` ofrece `detect_shapes()`, `play(archivo)`, `area`, `is_calm`, `hand_near(punto)` y `quit()`. Todas las coordenadas están en píxeles del proyector y los colores en BGR.

### Mesa real

Con el SDK de Kinect y OpenNI2 instalados, y la mesa vacía:

```bash
pip install -e ".[kinect]"
python -m magicboard calibrate
python -m games --config config/mesa.json
```

- Si el proyector no empieza en X = 1920, usa `calibrate --screen-x` y `ProjectorDisplay(position=(x, 0))`.
- Si OpenNI2 está en otra carpeta, indícala en la variable `OPENNI2_REDIST64`.
- La calibración antigua de `config/` también funciona, mientras la mesa no se haya movido.
- Si hay toques fantasma o no se detectan, ajusta `TouchConfig(offset_mm=..., band_mm=...)`, en la mesa (`Board(touch=...)`) o en un juego (`touch_config`).
- Si las piezas miden más de 4 cm de alto, sube `SceneConfig(max_piece_mm=...)`: lo que supera esa altura se toma por una mano.
- No proyectes un dibujo relleno del mismo color que la pieza que esperas en ese lugar: se descarta como luz proyectada. Si es inevitable, apágalo mientras `hand_near(punto)` sea verdadero, como hace Memoria.
- Los rangos de color parten de los juegos originales: un rojo puro (tono 0) cuenta como naranja. Ajústalos con `ShapeConfig(colors=...)`.
- `python -m magicboard record toma.npz` graba la cámara para probar después con `RecordedSource`.

Para agregar tu juego al menú, inclúyelo en `GAMES`, dentro de `games/menu.py`.

### Pruebas

```bash
python -m pytest
```

---

## **Instrucciones para el Desarrollo**

### **1. Instalación de Kinect SDK para Windows**

1. **Descargar el SDK de Kinect**
   - Visita la página oficial de Microsoft Kinect y descarga la versión compatible con tu dispositivo ([Kinect SDK](https://www.microsoft.com/en-us/download/details.aspx?id=40278)).
   
2. **Instalación del SDK**
   - Ejecuta el archivo descargado y sigue las instrucciones del asistente de instalación.
   - Asegúrate de instalar todos los componentes necesarios, como los drivers del sensor Kinect.

3. **Conectar el Kinect**
   - Conecta el sensor Kinect al puerto USB de tu computadora.
   - Asegúrate de que el adaptador de corriente del dispositivo esté correctamente conectado.

4. **Verificar el Funcionamiento**
   - Abre la herramienta **Kinect Studio** incluida en el SDK.
   - Comprueba que el sensor Kinect detecte el entorno físico y registre los datos de la cámara RGB y de profundidad.

5. **Configurar el Entorno de Desarrollo**
   - Asegúrate de que tu entorno de desarrollo esté configurado para trabajar con Kinect. Puedes utilizar lenguajes como Python o C#, asegurándote de que las bibliotecas necesarias estén instaladas.

### **2. Instalación de Dependencias de Software**

- Instala las bibliotecas requeridas para el entorno interactivo:
  ```bash
  pip install -r requirements.txt
  ```

### **3. Configuración del Hardware**

- Configura el videobeam para que proyecte sobre la mesa interactiva.
- Ajusta la posición del Kinect en un soporte estable a una altura de aproximadamente 2.4 metros, asegurándote de que enfoque toda el área de trabajo.

### **4. Ejecución del Entorno**

1. Clona este repositorio:
   ```bash
   git clone https://github.com/anthxnyR/MagicboARd
   cd MagicboARd
   ```

2. Ejecuta el programa principal:
   ```bash
   python main.py
   ```

3. Sigue las instrucciones en pantalla para seleccionar los juegos y ajustar las configuraciones del entorno interactivo.

---

## **Contribuciones**
Si deseas contribuir al proyecto, abre un **Pull Request** o contacta al equipo a través de [barriosanthony49@gmail.com](mailto:barriosanthony49@gmail.com).

---

**¡Gracias por explorar MagicboARd!** 🎮✨
