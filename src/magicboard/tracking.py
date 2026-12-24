"""Da identidad a detecciones sueltas entre un frame y el siguiente."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class _Track:
    id: int
    item: object
    seen: int = 1
    missed: int = 0
    active: bool = False


class Tracker:
    """Empareja por cercanía y filtra parpadeos.

    Una detección empieza tras `confirm` frames seguidos y termina tras `release`
    frames sin verse. Los elementos deben tener `id`, `x` e `y`.
    """

    def __init__(self, max_distance: float, confirm: int, release: int, key=lambda item: None):
        self.max_distance = max_distance
        self.confirm = confirm
        self.release = release
        self.key = key
        self.reset()

    def reset(self) -> None:
        self._tracks: list[_Track] = []
        self._next_id = 1

    @property
    def active(self) -> list:
        return [t.item for t in self._tracks if t.active]

    @property
    def ids(self) -> set[int]:
        """Identidades en curso, incluso las que aún no están confirmadas."""
        return {t.id for t in self._tracks}

    def update(self, items) -> tuple[list, list, list]:
        """Devuelve (empezaron, continúan, terminaron)."""
        items = list(items)
        pairs = sorted(
            (math.hypot(t.item.x - item.x, t.item.y - item.y), ti, ii)
            for ti, t in enumerate(self._tracks)
            for ii, item in enumerate(items)
            if self.key(t.item) == self.key(item)
        )
        matched_tracks, matched_items = set(), set()
        started, moved, ended = [], [], []

        def activate(track):
            if not track.active and track.seen >= self.confirm:
                track.active = True
                started.append(track.item)
                return True
            return False

        for distance, ti, ii in pairs:
            if distance > self.max_distance:
                break
            if ti in matched_tracks or ii in matched_items:
                continue
            matched_tracks.add(ti)
            matched_items.add(ii)
            track = self._tracks[ti]
            track.item, track.item.id = items[ii], track.id
            track.seen += 1
            track.missed = 0
            if not activate(track) and track.active:
                moved.append(track.item)

        kept = []
        for ti, track in enumerate(self._tracks):
            if ti not in matched_tracks:
                track.missed += 1
                if not track.active:
                    continue
                if track.missed >= self.release:
                    ended.append(track.item)
                    continue
            kept.append(track)
        for ii, item in enumerate(items):
            if ii not in matched_items:
                track = _Track(self._next_id, item)
                item.id = track.id
                self._next_id += 1
                activate(track)
                kept.append(track)
        self._tracks = kept
        return started, moved, ended
