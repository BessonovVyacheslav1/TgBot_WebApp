import sqlite3
from config import DB_NAME

def get_db_connection():
    """Создает подключение к базе с нужными настройками для многопоточности"""
    conn = sqlite3.connect(DB_NAME, timeout=20)
    # Позволяет обращаться к колонкам по именам: row['text'] вместо row[3]
    conn.row_factory = sqlite3.Row
    # Включаем режим WAL для стабильности при одновременном доступе
    conn.execute('PRAGMA journal_mode=WAL;')
    return conn

def init_db():
    with get_db_connection() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                user_name TEXT,
                text TEXT,
                is_bot INTEGER,
                is_read INTEGER DEFAULT 0,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                tg_msg_id INTEGER,
                media_group_id TEXT
            )
        ''')
        try:
            conn.execute('ALTER TABLE messages ADD COLUMN media_group_id TEXT')
        except sqlite3.OperationalError:
            pass


       
