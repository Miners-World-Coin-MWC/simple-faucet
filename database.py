import sqlite3
import time
import hashlib

from config import (
    active_challenges,
    CHALLENGE_EXPIRY
)

DB_FILE = "cooldowns.db"

# =========================================================
# DATABASE INIT
# =========================================================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            address TEXT PRIMARY KEY,
            last_claim INTEGER
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS claim_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            address TEXT,
            timestamp INTEGER
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS ip_claims (
            ip TEXT PRIMARY KEY,
            last_claim INTEGER
        )
    """)

    conn.commit()
    conn.close()

init_db()

# =========================================================
# HELPERS
# =========================================================
def format_remaining(seconds):
    hours, remainder = divmod(
        seconds,
        3600
    )
    minutes, seconds = divmod(
        remainder,
        60
    )
    if hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    if minutes > 0:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"

def mask_ip(ip):
    # IPv4
    if "." in ip:
        parts = ip.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.***.***"

    # IPv6
    if ":" in ip:
        parts = ip.split(":")
        return ":".join(parts[:2]) + ":****:****"

    return "Unknown"

# =========================================================
# CLAIM STORAGE
# =========================================================
def get_last_claim(address):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT last_claim FROM users WHERE address=?",
        (address,)
    )

    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def set_last_claim(address):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "REPLACE INTO users(address,last_claim) VALUES(?,?)",
        (
            address,
            int(time.time())
        )
    )

    conn.commit()
    conn.close()

def get_last_ip_claim(ip):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT last_claim FROM ip_claims WHERE ip=?",
        (ip,)
    )
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def set_last_ip_claim(ip):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "REPLACE INTO ip_claims(ip,last_claim) VALUES(?,?)",
        (
            ip,
            int(time.time())
        )
    )

    conn.commit()
    conn.close()

def log_claim(address):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO claim_history(
            address,
            timestamp
        )
        VALUES(?,?)
        """,
        (
            address,
            int(time.time())
        )
    )

    conn.commit()
    conn.close()

# =========================================================
# PROOF OF WORK
# =========================================================
def verify_pow(
    challenge,
    nonce,
    difficulty
):
    test = hashlib.sha256(
        f"{challenge}{nonce}".encode()
    ).hexdigest()

    return test.startswith(
        "0" * difficulty
    )

def cleanup_challenges():
    now = time.time()
    expired = []

    for challenge, data in active_challenges.items():
        if (
            now - data["created"]
            >
            CHALLENGE_EXPIRY
        ):
            expired.append(
                challenge
            )

    for challenge in expired:
        del active_challenges[
            challenge
        ]