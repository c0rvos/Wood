"""Check the release DLL against WOOD's Python reference implementation."""
import sqlite3
from contextlib import closing

import pytest

from backend import native_rank, wood


@pytest.mark.skipif(native_rank._rank is None, reason="Build native/ in release mode first")
def test_native_parity(monkeypatch):
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(wood.SCHEMA)
        for question in ["café garden", "garden café", "use a garden", "installing tools",
                         "project café garden", "café café garden", "use files", "使い方 日本語",
                         "organize project files", "organize project files"]:
            assert wood.remember(db, question, "A useful example", "owner")
        docs = db.execute("select e.*,f.features from wood_terms f join wood_examples e on e.rowid=f.rowid").fetchall()
        for q in ["use garden", "café café garden", "install tools", "project files", "unrelated", "日本語"]:
            tokens = wood.words(q)
            result = native_rank.scores(db, tokens, docs, wood.GENERIC, wood.LIMIT)
            assert result is not None
            assert list(result) == pytest.approx(wood.python_scores(db, tokens, docs),abs=1e-12)
        hits = wood.nearest(db, "organize project files")
        monkeypatch.setattr(native_rank, "_rank", None)
        assert hits and hits == wood.nearest(db, "organize project files")
