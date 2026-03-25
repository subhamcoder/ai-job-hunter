"""
Database — SQLite for persistent job tracking.
Prevents the bot from applying to the same job twice across multiple runs.
"""
import os
import sqlite3
from datetime import datetime
from contextlib import contextmanager

DB_PATH = os.getenv("DB_PATH", "data/jobs.db")


@contextmanager
def get_connection():
    """Context manager for SQLite connection."""
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create tables if they don't exist."""
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS seen_jobs (
                url         TEXT PRIMARY KEY,
                title       TEXT,
                company     TEXT,
                source      TEXT,
                first_seen  TEXT DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS applied_jobs (
                url         TEXT PRIMARY KEY,
                title       TEXT,
                company     TEXT,
                source      TEXT,
                match_score REAL,
                status      TEXT,
                message     TEXT,
                applied_at  TEXT DEFAULT (datetime('now', 'localtime'))
            );
        """)
    print(f"[DB] Initialized database at {DB_PATH}")


# ─── Seen Jobs (dedup scraped results) ───────────────────────────────────────

def is_seen(url: str) -> bool:
    """Return True if job URL was already scraped in a previous run."""
    with get_connection() as conn:
        row = conn.execute("SELECT 1 FROM seen_jobs WHERE url = ?", (url,)).fetchone()
        return row is not None


def mark_seen(jobs: list[dict]) -> None:
    """Bulk-insert newly scraped jobs into seen_jobs table."""
    with get_connection() as conn:
        conn.executemany(
            """INSERT OR IGNORE INTO seen_jobs (url, title, company, source)
               VALUES (:url, :title, :company, :source)""",
            jobs,
        )
    print(f"[DB] Marked {len(jobs)} jobs as seen")


def filter_new_jobs(jobs: list[dict]) -> list[dict]:
    """Return only jobs not seen in previous runs."""
    new_jobs = [j for j in jobs if not is_seen(j.get("url", ""))]
    skipped = len(jobs) - len(new_jobs)
    if skipped:
        print(f"[DB] Skipped {skipped} already-seen jobs (deduplication)")
    return new_jobs


# ─── Applied Jobs ────────────────────────────────────────────────────────────

def has_applied(url: str) -> bool:
    """Return True if this job was already applied to."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM applied_jobs WHERE url = ? AND status = 'SUCCESS'",
            (url,),
        ).fetchone()
        return row is not None


def save_application(result: dict) -> None:
    """Save a single application result."""
    with get_connection() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO applied_jobs
               (url, title, company, source, match_score, status, message, applied_at)
               VALUES (:url, :title, :company, :source, :match_score, :status, :message, :applied_at)""",
            {
                "url": result.get("url", ""),
                "title": result.get("title", ""),
                "company": result.get("company", ""),
                "source": result.get("source", ""),
                "match_score": result.get("match_score", 0),
                "status": result.get("status", ""),
                "message": result.get("message", ""),
                "applied_at": result.get("applied_at", datetime.now().isoformat()),
            },
        )


def save_applications(results: list[dict]) -> None:
    """Bulk save application results."""
    for result in results:
        save_application(result)
    print(f"[DB] Saved {len(results)} application records")


# ─── Stats ───────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    """Return summary stats from the database."""
    with get_connection() as conn:
        seen_count = conn.execute("SELECT COUNT(*) FROM seen_jobs").fetchone()[0]
        applied_counts = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM applied_jobs GROUP BY status"
        ).fetchall()
        applied = {row["status"]: row["cnt"] for row in applied_counts}
    return {
        "total_seen": seen_count,
        "total_applied": sum(applied.values()),
        "by_status": applied,
    }


if __name__ == "__main__":
    import os as _os
    _os.makedirs("data", exist_ok=True)
    init_db()
    print("Stats:", get_stats())
