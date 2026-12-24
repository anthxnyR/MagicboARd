"""Manos: elige un color y deja la silueta de tus manos en la mesa."""
from __future__ import annotations

from pathlib import Path

from magicboard import BGR, Button, Canvas, Game, Rect, TouchConfig, launch

ROOT = Path(__file__).resolve().parent.parent
TOUCH = TouchConfig(offset_mm=7, band_mm=50, max_distance=120)
"""Franja más alta que la normal: interesa la mano entera, no solo la yema."""


class Manos(Game):
    touch_config = TOUCH

    def on_start(self):
        area = self.board.area
        self.paper = Canvas(self.board.canvas.size)
        self.color = None
        self.painting = set()  # toques que empezaron fuera de los botones
        step = area.height / 4
        self.buttons = {
            color: Button(
                Rect(area.x0 + 30, area.y0 + step * i + 30, area.x0 + 130, area.y0 + step * i + 95),
                color.capitalize(), BGR[color],
            )
            for i, color in enumerate(("rojo", "verde", "azul", "amarillo"))
        }

    def on_touch_down(self, touch):
        chosen = next((c for c, b in self.buttons.items() if b.contains(touch)), None)
        if chosen:
            self.color = chosen
        else:
            self.painting.add(touch.id)
            self.paint(touch)

    def on_touch_move(self, touch):
        if touch.id in self.painting:
            self.paint(touch)

    def on_touch_up(self, touch):
        self.painting.discard(touch.id)

    def paint(self, touch):
        if self.color:
            self.paper.polygon(touch.contour, BGR[self.color], 6)

    def draw(self, canvas):
        canvas.pixels[:] = self.paper.pixels
        for color, button in self.buttons.items():
            button.draw(canvas, filled=True)
            if color == self.color:
                canvas.rect(button.rect, (255, 255, 255), 4)


if __name__ == "__main__":
    launch(Manos(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
