"""Clase base de los juegos."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .board import Board
    from .display import Canvas
    from .shapes import Piece, ShapeConfig
    from .touch import Touch, TouchConfig


class Game:
    """Hereda y sobrescribe solo los métodos que necesites.

    En cada frame el orden es: eventos, `update` y `draw`. `self.board` está
    disponible desde `on_start`.
    """

    board: "Board"
    track_pieces = False
    """Ponlo en True para recibir on_piece_placed y on_piece_removed.

    Llegan cuando la mesa queda quieta y sin manos encima.
    """

    touch_config: "TouchConfig | None" = None
    shape_config: "ShapeConfig | None" = None
    """Ajustes propios del juego; con None se usan los de la mesa."""
    sim_pieces: tuple = ()
    """Piezas con las que empieza el simulador."""

    def on_start(self) -> None: ...
    def on_stop(self) -> None: ...
    def on_touch_down(self, touch: "Touch") -> None: ...
    def on_touch_move(self, touch: "Touch") -> None: ...
    def on_touch_up(self, touch: "Touch") -> None: ...
    def on_piece_placed(self, piece: "Piece") -> None: ...
    def on_piece_removed(self, piece: "Piece") -> None: ...
    def on_key(self, key: str) -> None: ...
    def update(self, dt: float) -> None: ...
    def draw(self, canvas: "Canvas") -> None: ...
