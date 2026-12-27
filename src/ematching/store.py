"""Persistance SQLite : profils, offres, décisions humaines, audit, scores servis."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS seekers (
    id TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS offers (
    id TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, seeker_id TEXT NOT NULL,
    offer_id TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT,
    actor TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, target TEXT);
CREATE TABLE IF NOT EXISTS served_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, score REAL NOT NULL);
"""

_UPSERT = {
    "seekers": (
        "INSERT INTO seekers (id, data, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET data=excluded.data, "
        "updated_at=excluded.updated_at"
    ),
    "offers": (
        "INSERT INTO offers (id, data, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET data=excluded.data, "
        "updated_at=excluded.updated_at"
    ),
}
_SELECT_ONE = {
    "seekers": "SELECT data FROM seekers WHERE id = ?",
    "offers": "SELECT data FROM offers WHERE id = ?",
}
_SELECT_PAGE = {
    "seekers": "SELECT data FROM seekers ORDER BY id LIMIT ? OFFSET ?",
    "offers": "SELECT data FROM offers ORDER BY id LIMIT ? OFFSET ?",
}
_COUNT = {
    "seekers": "SELECT COUNT(*) FROM seekers",
    "offers": "SELECT COUNT(*) FROM offers",
    "decisions": "SELECT COUNT(*) FROM decisions",
}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    """Accès SQLite protégé par un verrou (une connexion partagée)."""

    def __init__(self, path: str = ":memory:") -> None:
        self._lock = threading.RLock()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            if path != ":memory:":
                # WAL : lectures et écritures concurrentes entre plusieurs workers
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        """Ferme la connexion SQLite."""
        with self._lock:
            self._conn.close()

    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            cursor = self._conn.execute(sql, params)
            self._conn.commit()
            return cursor

    def _fetch(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # -- documents (profils et offres) ---------------------------------------
    def upsert(self, table: str, doc_id: str, data: dict[str, Any]) -> bool:
        """Crée ou met à jour un document ; retourne True si création."""
        existed = self.get(table, doc_id) is not None
        payload = json.dumps(data, ensure_ascii=False)
        self._execute(_UPSERT[table], (doc_id, payload, _now()))
        return not existed

    def get(self, table: str, doc_id: str) -> dict[str, Any] | None:
        """Lit un document par identifiant."""
        rows = self._fetch(_SELECT_ONE[table], (doc_id,))
        return json.loads(rows[0]["data"]) if rows else None

    def page(self, table: str, limit: int, offset: int) -> list[dict[str, Any]]:
        """Liste paginée, triée par identifiant."""
        rows = self._fetch(_SELECT_PAGE[table], (limit, offset))
        return [json.loads(row["data"]) for row in rows]

    def count(self, table: str) -> int:
        """Nombre de lignes d'une table."""
        return int(self._fetch(_COUNT[table])[0][0])

    def delete_seeker(self, seeker_id: str) -> bool:
        """Efface un profil et ses décisions (droit à l'effacement)."""
        cursor = self._execute("DELETE FROM seekers WHERE id = ?", (seeker_id,))
        self._execute("DELETE FROM decisions WHERE seeker_id = ?", (seeker_id,))
        return cursor.rowcount > 0

    def delete_offer(self, offer_id: str) -> bool:
        """Supprime une offre et ses décisions."""
        cursor = self._execute("DELETE FROM offers WHERE id = ?", (offer_id,))
        self._execute("DELETE FROM decisions WHERE offer_id = ?", (offer_id,))
        return cursor.rowcount > 0

    # -- décisions humaines et audit -----------------------------------------
    def add_decision(
        self, seeker_id: str, offer_id: str, decision: str, reason: str, actor: str
    ) -> None:
        """Enregistre la décision d'un conseiller."""
        self._execute(
            "INSERT INTO decisions (seeker_id, offer_id, decision, reason, actor, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (seeker_id, offer_id, decision, reason, actor, _now()),
        )

    def decisions_for_offer(self, offer_id: str) -> list[dict[str, Any]]:
        """Décisions prises sur une offre, de la plus récente à la plus ancienne."""
        rows = self._fetch(
            "SELECT seeker_id, offer_id, decision, reason, actor, created_at "
            "FROM decisions WHERE offer_id = ? ORDER BY id DESC",
            (offer_id,),
        )
        return [dict(row) for row in rows]

    def log_event(self, actor: str, action: str, target: str | None = None) -> None:
        """Journal d'audit : aucune donnée personnelle, seulement des identifiants."""
        self._execute(
            "INSERT INTO events (ts, actor, action, target) VALUES (?, ?, ?, ?)",
            (_now(), actor, action, target),
        )

    def events(self, limit: int = 100) -> list[dict[str, Any]]:
        """Derniers événements d'audit."""
        rows = self._fetch(
            "SELECT ts, actor, action, target FROM events ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in rows]

    # -- scores servis (supervision de la dérive) ----------------------------
    def record_scores(self, scores: list[float]) -> None:
        """Mémorise les scores renvoyés aux conseillers."""
        with self._lock:
            self._conn.executemany(
                "INSERT INTO served_scores (ts, score) VALUES (?, ?)",
                [(_now(), s) for s in scores],
            )
            self._conn.commit()

    def recent_scores(self, window: int) -> list[float]:
        """Les `window` derniers scores servis."""
        rows = self._fetch(
            "SELECT score FROM served_scores ORDER BY id DESC LIMIT ?", (window,)
        )
        return [float(row["score"]) for row in rows]
