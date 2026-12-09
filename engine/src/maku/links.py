"""The links the owner keeps with each title (maku/core/links.py), in the order they put them."""

import sqlite3

from maku.core.links import Link


def links_of(conn: sqlite3.Connection, title_id: int) -> list[Link]:
    """A title's links, in the owner's order."""
    rows = conn.execute(
        "SELECT name, url FROM title_links WHERE title_id = ? ORDER BY position", (title_id,)
    ).fetchall()
    return [Link(row["name"], row["url"]) for row in rows]


def keep(conn: sqlite3.Connection, title_id: int, links: list[Link]) -> None:
    """Keeps these as the title's links, in this order, in place of the ones it had."""
    with conn:
        conn.execute("DELETE FROM title_links WHERE title_id = ?", (title_id,))
        conn.executemany(
            "INSERT INTO title_links (title_id, position, name, url) VALUES (?, ?, ?, ?)",
            [(title_id, at, link.name, link.url) for at, link in enumerate(links)],
        )
