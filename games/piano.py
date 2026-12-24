"""Piano: cada pieza de color deja en la mesa una tecla con su sonido.

1. Coloca las piezas y pulsa c para capturarlas.
2. Retira las piezas y pulsa r para empezar a tocar.
"""
from __future__ import annotations

from pathlib import Path

from magicboard import BLACK, COLORS, Game, ShapeConfig, SimPiece, launch

ROOT = Path(__file__).resolve().parent.parent
SOUNDS = {
    "rojo": "cardinal.mp3",
    "verde": "serpiente.mp3",
    "azul": "delfin.mp3",
    "amarillo": "pollito.mp3",
    "negro": "oso.mp3",
    "morado": "gato.mp3",
    "naranja": "perro.mp3",
}
SHAPES = ShapeConfig(colors={**COLORS, **BLACK})
MIN_GLOW = 0.3
"""Segundos mínimos que se ilumina una tecla, aunque no haya audio."""


SIM_PIECES = [
    SimPiece("cuadrado", "rojo", 380, 400),
    SimPiece("circulo", "verde", 530, 400),
    SimPiece("triangulo", "azul", 680, 400),
    SimPiece("rectangulo", "amarillo", 830, 400, 110),
    SimPiece("circulo", "morado", 450, 600),
    SimPiece("cuadrado", "negro", 700, 600),
]


class Piano(Game):
    shape_config = SHAPES
    sim_pieces = SIM_PIECES

    def on_start(self):
        self.keys = []
        self.playing = False
        self.glow = {}  # color -> segundos que le quedan encendido
        print("Coloca las piezas y pulsa c.")

    def on_key(self, key):
        if key == "c" and not self.playing:
            self.keys = self.board.detect_shapes()
            print(f"{len(self.keys)} piezas capturadas. Retíralas y pulsa r (o c para repetir).")
        elif key == "r" and self.keys:
            self.playing = True
            print("¡A tocar!")

    def on_touch_down(self, touch):
        if not self.playing:
            return
        for piece in self.keys:
            if piece.contains(touch) and piece.color not in self.glow:
                duration = self.board.play(ROOT / SOUNDS[piece.color])
                self.glow[piece.color] = max(duration, MIN_GLOW)

    def update(self, dt):
        self.glow = {color: left - dt for color, left in self.glow.items() if left > dt}

    def draw(self, canvas):
        for piece in self.keys:
            if piece.color in self.glow:
                canvas.polygon(piece.contour, piece.bgr)
                if piece.color == "negro":  # el proyector no puede pintar negro
                    canvas.polygon(piece.contour, (255, 255, 255), 3)


if __name__ == "__main__":
    launch(Piano(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
