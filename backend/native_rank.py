"""Optional local accelerator; no FFI calls on unsupported platforms."""
import ctypes as c
from pathlib import Path
import sys


def _load():
    if sys.platform != "win32":
        return None
    root = Path(__file__).resolve().parents[1]
    for path in (root/"native/target/release/wood_rank.dll", root/"backend/wood_rank.dll"):
        try:
            rank = c.CDLL(str(path)).wood_rank_v1
            rank.argtypes = [c.c_char_p]*4 + [c.POINTER(c.c_double), c.c_size_t]
            rank.restype = c.c_bool
            return rank
        except (OSError, AttributeError):
            continue


_rank = _load()


def scores(db, tokens, candidates, generic, limit):
    if _rank is None:
        return None
    # FTS stores the exact output of words(), including order and repetitions.
    corpus = db.execute("""select cast(group_concat(features,char(10)) as blob)
        from (select features from wood_terms limit ?)""", (limit,)).fetchone()[0]
    if not corpus:
        return None
    out = (c.c_double * len(candidates))()
    batch = "\n".join(row["features"] for row in candidates).encode()
    if _rank(" ".join(tokens).encode(), corpus, batch, " ".join(generic).encode(), out, len(out)):
        return out
