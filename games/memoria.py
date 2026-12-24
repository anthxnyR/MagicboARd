"""Memoria: cada pieza esconde un animal, y hay que encontrar las parejas.

1. Coloca un número par de piezas (hasta 10) y pulsa c para repartir los animales.
2. Levanta dos piezas para ver qué esconden. Si no coinciden, devuélvelas.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path

import cv2

from magicboard import Game, Rect, SimPiece, launch

ROOT = Path(__file__).resolve().parent.parent
ANIMALS = ["leon", "elefante", "gato", "perro", "pajarito"]
IMAGE_SIZE = 80
REVEAL_DELAY = 1.0
"""Segundos entre que se retira una pieza y aparece su animal."""
MATCH_TIME = 3.0
"""Segundos que se queda a la vista una pareja encontrada."""
HAND_PAUSE = 0.6
"""Al acercar la mano el animal se apaga, para que la cámara vea la pieza sin luz encima."""


@dataclass
class Card:
    animal: str
    kind: str
    color: str
    x: float
    y: float
    piece_id: int | None
    """Pieza que la tapa; None si la levantaron."""
    lifted_for: float = 0.0
    dark_for: float = 0.0
    found: bool = False


SIM_PIECES = [
    SimPiece("cuadrado", "rojo", 400, 400),
    SimPiece("circulo", "verde", 640, 400),
    SimPiece("triangulo", "azul", 880, 400),
    SimPiece("cuadrado", "amarillo", 400, 640),
    SimPiece("circulo", "morado", 640, 640),
    SimPiece("triangulo", "naranja", 880, 640),
]


class Memoria(Game):
    sim_pieces = SIM_PIECES
    track_pieces = True

    def on_start(self):
        self.pieces = {}
        self.cards = []
        self.shown = []  # cartas a la vista, máximo dos
        self.checked = False
        self.match_left = 0.0
        self.confetti = None
        print("Coloca un número par de piezas y pulsa c.")

    def on_stop(self):
        if self.confetti is not None:
            self.confetti.release()

    def on_key(self, key):
        if key != "c" or self.cards:
            return
        count = len(self.pieces)
        if count < 2 or count % 2 or count > 2 * len(ANIMALS):
            print(f"Veo {count} piezas; debe ser un número par entre 2 y {2 * len(ANIMALS)}.")
            return
        self.cards = [
            Card(animal, p.kind, p.color, p.x, p.y, p.id)
            for animal, p in zip(self.deal(count // 2), self.pieces.values())
        ]
        print(f"{count} piezas repartidas. ¡A jugar!")

    def deal(self, pairs):
        animals = random.sample(ANIMALS, pairs) * 2
        random.shuffle(animals)
        return animals

    def on_piece_placed(self, piece):
        self.pieces[piece.id] = piece
        lifted = [c for c in self.cards if c.piece_id is None and not c.found]

        def distance(card):
            return math.hypot(card.x - piece.x, card.y - piece.y)

        same = [c for c in lifted if (c.kind, c.color) == (piece.kind, piece.color)]
        # Si la luz engañó a la cámara con el color, vale la que esté en su sitio.
        card = min(same or [c for c in lifted if distance(c) < 60], key=distance, default=None)
        if card is not None:
            card.piece_id, card.x, card.y = piece.id, piece.x, piece.y
            card.lifted_for = 0.0
            if card in self.shown and not self.match_left:
                self.shown.remove(card)
                self.checked = False

    def on_piece_removed(self, piece):
        self.pieces.pop(piece.id, None)
        for card in self.cards:
            if card.piece_id == piece.id:
                card.piece_id = None

    def update(self, dt):
        for card in self.cards:
            if card.piece_id is None and not card.found:
                card.lifted_for += dt
                near = self.board.hand_near((card.x, card.y))
                card.dark_for = HAND_PAUSE if near else max(0.0, card.dark_for - dt)
                if card.lifted_for >= REVEAL_DELAY and len(self.shown) < 2 and card not in self.shown:
                    self.shown.append(card)

        if len(self.shown) == 2 and not self.checked:
            self.checked = True
            if self.shown[0].animal == self.shown[1].animal:
                self.board.play(ROOT / "sounds/correct.mp3")
                self.match_left = MATCH_TIME
            else:
                self.board.play(ROOT / "sounds/incorrect.mp3")
        elif self.match_left:
            self.match_left = max(0.0, self.match_left - dt)
            if not self.match_left:
                for card in self.shown:
                    card.found = True
                self.shown = []
                self.checked = False
                if all(card.found for card in self.cards):
                    self.board.play(ROOT / "sounds/victory.mp3")
                    self.confetti = cv2.VideoCapture(str(ROOT / "videos/confetti.mp4"))

    def draw(self, canvas):
        if self.confetti is not None:
            ok, frame = self.confetti.read()
            if ok:
                canvas.pixels[:] = cv2.resize(frame, canvas.size)
            else:
                self.board.quit()
            return
        half = IMAGE_SIZE / 2
        for card in self.shown:
            if not card.dark_for:
                rect = Rect(card.x - half, card.y - half, card.x + half, card.y + half)
                canvas.image(ROOT / f"images/{card.animal}.png", rect)


if __name__ == "__main__":
    launch(Memoria(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
