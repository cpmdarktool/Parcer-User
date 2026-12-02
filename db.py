import sqlite3

conn = sqlite3.connect("nft_parser.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id INTEGER,
    phone TEXT,
    session_string TEXT,
    username TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id INTEGER,
    account_phone TEXT,
    user_id INTEGER,
    username TEXT,
    first_name TEXT,
    chat_name TEXT,
    gift_slug TEXT,
    tg_level INTEGER,
    collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
conn.commit()


def add_account(tg_user_id, phone, session_string, username):
    cur.execute(
        "INSERT OR REPLACE INTO accounts (tg_user_id, phone, session_string, username) VALUES (?,?,?,?)",
        (tg_user_id, phone, session_string, username)
    )
    conn.commit()


def get_accounts(tg_user_id):
    cur.execute("SELECT phone, username FROM accounts WHERE tg_user_id=? ORDER BY id", (tg_user_id,))
    return cur.fetchall()


def get_session(tg_user_id, phone):
    cur.execute(
        "SELECT session_string FROM accounts WHERE tg_user_id=? AND phone=?",
        (tg_user_id, phone)
    )
    row = cur.fetchone()
    return row[0] if row else None


def save_owner(tg_user_id, account_phone, user_id, username, first_name, chat_name, gift_slug, tg_level):
    cur.execute(
        "INSERT INTO owners (tg_user_id, account_phone, user_id, username, first_name, chat_name, gift_slug, tg_level) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (tg_user_id, account_phone, user_id, username, first_name, chat_name, gift_slug, tg_level)
    )
    conn.commit()


def export_rows(tg_user_id):
    cur.execute(
        "SELECT account_phone, user_id, username, first_name, chat_name, gift_slug, tg_level, collected_at "
        "FROM owners WHERE tg_user_id=? ORDER BY id",
        (tg_user_id,)
    )
    return cur.fetchall()

