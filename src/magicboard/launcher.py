"""Arranque común de los juegos desde la línea de comandos."""
from __future__ import annotations

import argparse
from copy import copy

from .board import Board
from .game import Game


def board_from_args(config, sim_pieces=(), description: str | None = None) -> Board:
    """Mesa real, o simulada con `--sim`. `config` es la calibración por defecto."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--sim", action="store_true", help="usa el simulador con mouse")
    parser.add_argument("--config", default=config, help="archivo de calibración")
    args = parser.parse_args()
    if args.sim:
        return Board.simulated([copy(piece) for piece in sim_pieces])
    return Board.from_config(args.config)


def launch(game: Game, config, description: str | None = None) -> None:
    board_from_args(config, game.sim_pieces, description).run(game)
