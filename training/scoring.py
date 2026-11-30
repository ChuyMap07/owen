"""Compatibilidad: la puntuación vive en owen/core/scoring.py (la usa también el autoexamen)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from owen.core.scoring import IGNORED_ARGS, args_match, score, summarize  # noqa: E402,F401
