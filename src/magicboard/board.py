"""La mesa: une cámara, detección, proyector y sonido, y ejecuta los juegos."""
from __future__ import annotations

import time

from .audio import Audio
from .calibration import Calibration
from .display import CLOSED, ESC, Canvas, ProjectorDisplay
from .game import Game
from .geometry import Rect
from .scene import Scene, SceneConfig
from .shapes import Piece, ShapeConfig, ShapeDetector
from .sources import KinectSource
from .touch import TouchConfig, TouchDetector
from .tracking import Tracker


class Board:
    def __init__(
        self,
        source,
        calibration: Calibration,
        display=None,
        audio=None,
        touch: TouchConfig | None = None,
        shapes: ShapeConfig | None = None,
        scene: SceneConfig | None = None,
        clock=time.monotonic,
    ):
        self.source = source
        self.calibration = calibration
        self.display = display or ProjectorDisplay(calibration.projector_size)
        self.audio = audio or Audio()
        self.clock = clock
        self.touch_detector = TouchDetector(calibration, touch)
        self.shape_detector = ShapeDetector(calibration, shapes)
        self.scene = Scene(calibration, scene)
        self.canvas = Canvas(calibration.projector_size)
        self.frame = None
        """Último frame leído, por si un juego necesita la imagen cruda."""
        self.closed = False
        """True si cerraron la ventana; ya no se ejecutan más juegos."""
        self._is_open = False
        self._quit = False

    @classmethod
    def from_config(cls, path, source=None, **options) -> "Board":
        """Mesa real a partir de un archivo de calibración."""
        return cls(source or KinectSource(), Calibration.load(path), **options)

    @classmethod
    def simulated(cls, pieces=(), calibration: Calibration | None = None, headless=False, **options):
        """Mesa simulada: el mouse hace de dedo y las piezas son virtuales."""
        from .simulator import Simulator

        simulator = Simulator(pieces, calibration, headless=headless)
        return cls(simulator, simulator.calibration, display=simulator, **options)

    @property
    def area(self) -> Rect:
        """Zona interactiva, en píxeles del proyector."""
        return self.calibration.area

    # --- Para los juegos ----------------------------------------------------

    def detect_shapes(self) -> list[Piece]:
        """Piezas visibles ahora mismo, sin contar manos ni dibujos proyectados."""
        if self.frame is None:
            return []
        colors = self.shape_detector.config.colors
        found = self.shape_detector.detect(self.frame.color)
        return [p for p in found if self.scene.is_real(p, (colors[p.color][0][0], colors[p.color][1][0]))]

    @property
    def is_calm(self) -> bool:
        """True si no hay manos sobre la mesa y nada se mueve."""
        return self.scene.calm

    def hand_near(self, point, radius: float = 80) -> bool:
        """True si hay una mano cerca de un punto, aunque no toque la mesa."""
        return self.scene.hand_near(point, radius)

    def play(self, path) -> float:
        return self.audio.play(path)

    def quit(self) -> None:
        """Termina el juego actual al acabar este frame."""
        self._quit = True

    # --- Ciclo de vida ------------------------------------------------------

    def open(self) -> None:
        if self._is_open:
            return
        opened = []
        try:
            for part in dict.fromkeys((self.source, self.display, self.audio)):
                part.open()
                opened.append(part)
        except Exception:
            for part in reversed(opened):
                part.close()
            raise
        self._is_open = True
        self.closed = False

    def close(self) -> None:
        if self._is_open:
            self._is_open = False
            for part in reversed(dict.fromkeys((self.source, self.display, self.audio))):
                part.close()

    def __enter__(self) -> "Board":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def run(self, game: Game) -> None:
        """Ejecuta un juego hasta que llame a `quit` o se pulse q o Esc.

        Dentro de `with board:` la mesa queda abierta para ejecutar otro después.
        """
        owns_board = not self._is_open
        self.open()
        detectors = self.touch_detector, self.shape_detector
        if game.touch_config:
            self.touch_detector = TouchDetector(self.calibration, game.touch_config)
        if game.shape_config:
            self.shape_detector = ShapeDetector(self.calibration, game.shape_config)
        try:
            self._loop(game)
        finally:
            self.touch_detector, self.shape_detector = detectors
            if owns_board:
                self.close()

    def _loop(self, game: Game) -> None:
        t, s = self.touch_detector.config, self.shape_detector.config
        touches = Tracker(t.max_distance, t.confirm_frames, t.release_frames)
        pieces = Tracker(
            s.max_distance, s.confirm_frames, s.release_frames, key=lambda p: (p.kind, p.color)
        )
        self._quit = self.closed
        self._ignored = None
        self.scene.reset()
        self.canvas.clear()
        game.board = self
        started = False
        previous = self.clock()
        try:
            while not self._quit:
                frame = self.source.read()
                if frame is not None:
                    self.frame = frame
                    self.scene.observe(frame)
                    if not started:  # on_start ya puede usar detect_shapes
                        started = True
                        game.on_start()
                    now = self.clock()
                    self._dispatch(game, touches, pieces)
                    game.update(now - previous)
                    previous = now
                    self.canvas.clear()
                    game.draw(self.canvas)
                    self.display.show(self.canvas.pixels)
                    self.scene.projected(self.canvas.pixels)
                key = self.display.poll_key()
                if key == CLOSED:
                    self.closed = self._quit = True
                elif key in ("q", ESC):
                    self._quit = True
                elif key is not None and started:
                    game.on_key(key)
        finally:
            self._quit = False
            if started:
                game.on_stop()

    def _dispatch(self, game: Game, touches: Tracker, pieces: Tracker) -> None:
        down, move, up = touches.update(self.touch_detector.detect(self.frame.depth))
        if self._ignored is None:
            # Un dedo que ya estaba apoyado, por ejemplo en el menú, no toca este juego.
            self._ignored = touches.ids
        for handler, items in (
            (game.on_touch_up, up),
            (game.on_touch_down, down),
            (game.on_touch_move, move),
        ):
            for item in items:
                if item.id not in self._ignored:
                    handler(item)
        if game.track_pieces and self.scene.calm:  # una mano tapa piezas: mejor esperar
            placed, _, removed = pieces.update(self.detect_shapes())
            for piece in removed:
                game.on_piece_removed(piece)
            for piece in placed:
                game.on_piece_placed(piece)
