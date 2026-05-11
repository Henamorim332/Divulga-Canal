import os
import sqlite3
import logging
from contextlib import contextmanager

logger = logging.getLogger(__name__)

DB_PATH = os.environ.get('DB_PATH', '/data/queue.db')


@contextmanager
def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_conn() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS queue (
                position       INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id     INTEGER NOT NULL UNIQUE,
                message_type   TEXT DEFAULT 'unknown',
                media_group_id TEXT DEFAULT NULL,
                all_message_ids TEXT DEFAULT NULL,
                active         BOOLEAN DEFAULT 1
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS state (
                id            INTEGER PRIMARY KEY DEFAULT 1,
                current_index INTEGER DEFAULT 0,
                paused        BOOLEAN DEFAULT 0
            )
        ''')
        conn.execute('''
            INSERT OR IGNORE INTO state (id, current_index, paused)
            VALUES (1, 0, 0)
        ''')
    logger.info(f'[DB] Banco inicializado em {DB_PATH}')


def media_group_exists(media_group_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            'SELECT 1 FROM queue WHERE media_group_id = ? LIMIT 1',
            (media_group_id,),
        ).fetchone()
    return row is not None


def append_album_message(media_group_id: str, message_id: int) -> None:
    """Adiciona um message_id extra ao álbum já registrado na fila."""
    with get_conn() as conn:
        row = conn.execute(
            'SELECT all_message_ids FROM queue WHERE media_group_id = ?',
            (media_group_id,),
        ).fetchone()
        if row:
            current = row['all_message_ids'] or ''
            ids = [i for i in current.split(',') if i]
            if str(message_id) not in ids:
                ids.append(str(message_id))
                conn.execute(
                    'UPDATE queue SET all_message_ids = ? WHERE media_group_id = ?',
                    (','.join(ids), media_group_id),
                )


def add_message(message_id: int, message_type: str = 'unknown', media_group_id: str | None = None) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            '''INSERT OR IGNORE INTO queue
               (message_id, message_type, media_group_id, all_message_ids, active)
               VALUES (?, ?, ?, ?, 1)''',
            (message_id, message_type, media_group_id, str(message_id)),
        )
        return cur.lastrowid or 0


def clear_queue() -> int:
    with get_conn() as conn:
        cur = conn.execute('DELETE FROM queue')
        conn.execute('UPDATE state SET current_index = 0')
        return cur.rowcount


def remove_by_position(position: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute('DELETE FROM queue WHERE position = ?', (position,))
        return cur.rowcount > 0


def get_queue_list() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT position, message_id, message_type, active FROM queue ORDER BY position ASC'
        ).fetchall()
    return [dict(r) for r in rows]


def mark_inactive(message_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            'UPDATE queue SET active = 0 WHERE message_id = ? AND active = 1',
            (message_id,),
        )
        changed = cur.rowcount > 0
    if changed:
        logger.info(f'[DB] message_id={message_id} marcado como inativo')
    return changed


def get_active_messages() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT position, message_id, message_type, all_message_ids FROM queue WHERE active = 1 ORDER BY position ASC'
        ).fetchall()
    return [dict(r) for r in rows]


def get_state() -> dict:
    with get_conn() as conn:
        row = conn.execute(
            'SELECT current_index, paused FROM state WHERE id = 1'
        ).fetchone()
    return dict(row) if row else {'current_index': 0, 'paused': 0}


def set_index(index: int):
    with get_conn() as conn:
        conn.execute('UPDATE state SET current_index = ? WHERE id = 1', (index,))


def set_paused(paused: bool):
    with get_conn() as conn:
        conn.execute(
            'UPDATE state SET paused = ? WHERE id = 1',
            (1 if paused else 0,),
        )


def total_active() -> int:
    with get_conn() as conn:
        row = conn.execute(
            'SELECT COUNT(*) FROM queue WHERE active = 1'
        ).fetchone()
    return row[0] if row else 0
