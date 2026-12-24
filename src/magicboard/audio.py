"""Sonidos. Si el equipo no tiene salida de audio, el juego sigue en silencio."""
from __future__ import annotations

import warnings


class Audio:
    def __init__(self):
        self._sounds = {}
        self._mixer = None

    def open(self) -> None:
        import pygame

        try:
            pygame.mixer.init()
            self._mixer = pygame.mixer
        except pygame.error as error:
            warnings.warn(f"Sin audio: {error}", stacklevel=2)

    def play(self, path) -> float:
        """Reproduce un archivo y devuelve su duración en segundos (0 si no hay audio)."""
        if self._mixer is None:
            return 0.0
        key = str(path)
        if key not in self._sounds:
            self._sounds[key] = self._mixer.Sound(key)
        self._sounds[key].play()
        return self._sounds[key].get_length()

    def close(self) -> None:
        self._sounds.clear()
        if self._mixer is not None:
            self._mixer.quit()
            self._mixer = None
