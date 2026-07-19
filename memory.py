"""Long-term memory: facts, summaries, lore, chat history."""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent / "data"
DB_PATH = DATA_DIR / "memory.db"


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                content TEXT NOT NULL UNIQUE,
                importance INTEGER DEFAULT 5,
                last_used REAL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                message_from INTEGER,
                message_to INTEGER,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS lore (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                keywords TEXT DEFAULT '',
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )


def add_message(role: str, content: str) -> int:
    now = time.time()
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
            (role, content, now),
        )
        return int(cur.lastrowid)


def get_recent_messages(limit: int = 40) -> list[dict[str, str]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def message_count() -> int:
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM messages").fetchone()
    return int(row["c"])


def add_fact(category: str, content: str, importance: int = 5) -> None:
    content = content.strip()
    if not content or len(content) < 3:
        return
    now = time.time()
    with _connect() as conn:
        existing = conn.execute(
            "SELECT id, importance FROM facts WHERE content = ?",
            (content,),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE facts SET importance = ?, last_used = ? WHERE id = ?",
                (max(importance, existing["importance"]), now, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO facts (category, content, importance, last_used, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (category, content, importance, now, now),
            )


def add_facts_bulk(facts: list[dict[str, Any]]) -> int:
    n = 0
    for f in facts:
        add_fact(
            str(f.get("category", "general")),
            str(f.get("content", "")),
            int(f.get("importance", 5)),
        )
        n += 1
    return n


def search_facts(query: str, limit: int = 25) -> list[dict[str, Any]]:
    tokens = [t for t in re.findall(r"[а-яёa-z0-9]{3,}", query.lower()) if t]
    with _connect() as conn:
        all_facts = conn.execute(
            "SELECT id, category, content, importance FROM facts "
            "ORDER BY importance DESC, last_used DESC"
        ).fetchall()

    scored: list[tuple[int, dict[str, Any]]] = []
    for row in all_facts:
        text = f"{row['category']} {row['content']}".lower()
        score = row["importance"]
        if tokens:
            hits = sum(1 for t in tokens if t in text)
            if hits == 0:
                score = max(0, score - 3)
            else:
                score += hits * 3
        scored.append(
            (
                score,
                {
                    "id": row["id"],
                    "category": row["category"],
                    "content": row["content"],
                    "importance": row["importance"],
                },
            )
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    top = [item for _, item in scored[:limit]]

    if top:
        now = time.time()
        with _connect() as conn:
            for item in top:
                conn.execute(
                    "UPDATE facts SET last_used = ? WHERE id = ?",
                    (now, item["id"]),
                )
    return top


def add_summary(content: str, message_from: int, message_to: int) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO summaries (content, message_from, message_to, created_at) "
            "VALUES (?, ?, ?, ?)",
            (content.strip(), message_from, message_to, time.time()),
        )


def get_recent_summaries(limit: int = 8) -> list[str]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT content FROM summaries ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [r["content"] for r in reversed(rows)]


def add_lore(title: str, content: str, keywords: str = "") -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO lore (title, content, keywords, created_at) VALUES (?, ?, ?, ?)",
            (title.strip(), content.strip(), keywords.strip(), time.time()),
        )


def list_lore() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, title, content, keywords FROM lore ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def search_lore(query: str, limit: int = 6) -> list[dict[str, Any]]:
    q = query.lower()
    items = list_lore()
    scored = []
    for item in items:
        blob = f"{item['title']} {item['content']} {item['keywords']}".lower()
        score = sum(1 for w in re.findall(r"[а-яёa-z0-9]{3,}", q) if w in blob)
        if score or not q.strip():
            scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [i for _, i in scored[:limit]]


def get_meta(key: str, default: str = "") -> str:
    with _connect() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(key: str, value: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def clear_chat(keep_memory: bool = True) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM messages")
        if not keep_memory:
            conn.execute("DELETE FROM facts")
            conn.execute("DELETE FROM summaries")
            conn.execute("DELETE FROM lore")


def memory_stats() -> dict[str, int]:
    with _connect() as conn:
        return {
            "messages": conn.execute("SELECT COUNT(*) AS c FROM messages").fetchone()["c"],
            "facts": conn.execute("SELECT COUNT(*) AS c FROM facts").fetchone()["c"],
            "summaries": conn.execute("SELECT COUNT(*) AS c FROM summaries").fetchone()["c"],
            "lore": conn.execute("SELECT COUNT(*) AS c FROM lore").fetchone()["c"],
        }


def build_memory_block(user_message: str) -> str:
    facts = search_facts(user_message, limit=20)
    notes = search_lore(user_message, limit=5)
    summaries = get_recent_summaries(limit=6)
    user_profile = get_meta("user_profile", "")
    custom_style = get_meta("custom_style", "") or get_meta("persona", "")

    parts: list[str] = []
    if user_profile:
        parts.append(f"### Профиль пользователя\n{user_profile}")
    if custom_style:
        parts.append(f"### Предпочтительный стиль\n{custom_style}")
    if summaries:
        parts.append("### Краткие итоги прошлых разговоров\n" + "\n".join(f"- {s}" for s in summaries))
    if facts:
        parts.append(
            "### Запомненные факты\n"
            + "\n".join(f"- [{f['category']}] {f['content']}" for f in facts)
        )
    if notes:
        parts.append(
            "### Заметки / контекст\n"
            + "\n".join(f"- **{n['title']}**: {n['content']}" for n in notes)
        )
    return "\n\n".join(parts)


def export_all() -> dict[str, Any]:
    with _connect() as conn:
        return {
            "facts": [dict(r) for r in conn.execute("SELECT * FROM facts").fetchall()],
            "summaries": [dict(r) for r in conn.execute("SELECT * FROM summaries").fetchall()],
            "lore": [dict(r) for r in conn.execute("SELECT * FROM lore").fetchall()],
            "meta": {r["key"]: r["value"] for r in conn.execute("SELECT * FROM meta").fetchall()},
        }


def import_facts_from_text(text: str) -> int:
    """Parse LLM JSON array of facts."""
    text = text.strip()
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        return 0
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return 0
    if not isinstance(data, list):
        return 0
    return add_facts_bulk(data)
