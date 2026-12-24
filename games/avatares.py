"""Avatares: elige un dibujo y coloréalo tocando cada zona.

Tecla s = guardar. El nombre y el grupo se escriben en la consola, y el dibujo queda
en la carpeta avatars/ para usarlo en Simón Dice.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from magicboard import Button, Game, Rect, TouchConfig, grid, launch

ROOT = Path(__file__).resolve().parent.parent
TOUCH = TouchConfig(offset_mm=7, band_mm=15)
DRAWINGS = {
    "Dinosaurio": "dinosaurio", "Mago": "mago", "Robot": "robot",
    "Sirena": "sirena", "Superheroe": "superheroe", "Superheroina": "superheroina",
}
COLORS = [
    (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255), (255, 0, 255),
    (255, 255, 0), (128, 0, 128), (152, 194, 229), (0, 0, 0),
]
WHITE = (255, 255, 255)
BAR_WIDTH = 170


class ColoringPage:
    """Dibujo de líneas dividido en zonas cerradas que se pintan enteras."""

    def __init__(self, path, size):
        image = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
        if image is None or image.ndim != 3 or image.shape[2] != 4:
            raise ValueError(f"El dibujo debe ser un PNG con transparencia: {path}")
        width, height = size
        scale = min(width / image.shape[1], height / image.shape[0])
        w, h = round(image.shape[1] * scale), round(image.shape[0] * scale)
        image = cv2.resize(image, (w, h), interpolation=cv2.INTER_LINEAR)
        x, y = (width - w) // 2, (height - h) // 2

        self.ink = np.zeros((height, width), np.uint8)  # 0 = línea o fondo, 255 = papel
        # El papel de los dibujos no llega a blanco puro (253): 250 lo lleva a 255.
        gray = cv2.cvtColor(image[:, :, :3], cv2.COLOR_BGR2GRAY)
        self.ink[y : y + h, x : x + w] = cv2.multiply(gray, image[:, :, 3], scale=1 / 250)
        self.zones = cv2.connectedComponents((self.ink > 128).astype(np.uint8), connectivity=4)[1]
        self.pixels = cv2.cvtColor(self.ink, cv2.COLOR_GRAY2BGR)

    def paint(self, x, y, color) -> bool:
        """Pinta la zona del punto; sobre una línea, la zona más cercana."""
        x, y, reach = int(x), int(y), 12
        x0, y0 = max(x - reach, 0), max(y - reach, 0)
        window = self.zones[y0 : max(y + reach + 1, 0), x0 : max(x + reach + 1, 0)]
        ys, xs = np.nonzero(window)
        if not len(xs):
            return False
        nearest = np.argmin((xs + x0 - x) ** 2 + (ys + y0 - y) ** 2)
        zone = self.zones == window[ys[nearest], xs[nearest]]
        shade = self.ink[zone][:, None] / 255  # conserva el borde suave de las líneas
        self.pixels[zone] = (np.array(color) * shade).round()
        return True


class Avatares(Game):
    touch_config = TOUCH
    folder = ROOT / "avatars"

    def on_start(self):
        area = self.board.area
        self.page = None
        self.color = COLORS[0]
        self.painting = set()  # toques que empezaron coloreando
        self.choices = dict(zip(DRAWINGS, grid(area, 2, 3, gap=20)))
        self.paper = Rect(area.x0 + BAR_WIDTH, area.y0, area.x1, area.y1)
        cells = grid(Rect(area.x0 + 60, area.y0, area.x0 + 110, area.y1), len(COLORS), 1, gap=8)
        self.palette = [Button(cell, color=color) for cell, color in zip(cells, COLORS)]
        print("Toca un dibujo para colorearlo. Pulsa s para guardarlo.")

    def on_touch_down(self, touch):
        if self.page is None:
            name = next((n for n, rect in self.choices.items() if rect.contains(touch)), None)
            if name:
                size = int(self.paper.width), int(self.paper.height)
                self.page = ColoringPage(ROOT / f"drawings/{DRAWINGS[name]}.png", size)
            return
        button = next((b for b in self.palette if b.contains(touch)), None)
        if button:
            self.color = button.color
        elif self.paper.contains(touch):
            self.painting.add(touch.id)
            self.on_touch_move(touch)

    def on_touch_move(self, touch):
        if touch.id in self.painting:
            self.page.paint(touch.x - self.paper.x0, touch.y - self.paper.y0, self.color)

    def on_touch_up(self, touch):
        self.painting.discard(touch.id)

    def on_key(self, key):
        if key != "s" or self.page is None:
            return
        name = file_part(self.ask("Nombre del niño: "))
        group = file_part(self.ask("Grupo: "))
        if not name or not group:
            print("No se guardó: hacen falta el nombre y el grupo.")
            return
        path = self.folder / f"{name}_{group}.png"
        self.folder.mkdir(exist_ok=True)
        path.write_bytes(cv2.imencode(".png", self.page.pixels)[1].tobytes())
        print(f"Guardado en {path}")
        self.board.quit()

    def ask(self, question):
        return input(question)

    def draw(self, canvas):
        if self.page is None:
            for name, rect in self.choices.items():
                canvas.rect(rect, WHITE, 2)
                picture = Rect(rect.x0 + 10, rect.y0 + 10, rect.x1 - 10, rect.y1 - 40)
                canvas.image(ROOT / f"drawings/{DRAWINGS[name]}.png", picture, keep_aspect=True)
                canvas.text(name, (rect.center[0], rect.y1 - 20), 0.7)
            return
        x, y = int(self.paper.x0), int(self.paper.y0)
        height, width = self.page.ink.shape
        canvas.pixels[y : y + height, x : x + width] = self.page.pixels
        for button in self.palette:
            button.draw(canvas, filled=True)
            chosen = button.color == self.color
            canvas.rect(button.rect, WHITE if chosen else (90, 90, 90), 5 if chosen else 1)


def file_part(text):
    """Deja solo letras, números y guiones bajos, para usarlo en el nombre del archivo."""
    return "".join(c for c in text.strip().replace(" ", "_") if c.isalnum() or c == "_").strip("_")


if __name__ == "__main__":
    launch(Avatares(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
