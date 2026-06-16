import os
import time
import struct
import hashlib
import sqlite3
import requests
import ecdsa
import base58
import bech32
import secrets
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, request, jsonify, render_template
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)

limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["100 per hour"]
)

# =========================================================
# CONFIG
# =========================================================
COOLDOWN = 3600
API_BASE = "https://api.minersworld.org"
LAUNCH_DATE = 1780012800
active_challenges = {}
POW_DIFFICULTY = 4
CHALLENGE_EXPIRY = 300
LOW_BALANCE_ALERT_SENT = False

# =========================================================
# PRIVATE KEY LOADING
# =========================================================
def wif_to_hex(wif):
    decoded = base58.b58decode(wif)
    # remove checksum
    payload = decoded[:-4]
    # remove version byte
    payload = payload[1:]
    # compressed WIF
    if len(payload) == 33 and payload[-1] == 0x01:
        payload = payload[:-1]
    return payload.hex()

RAW_KEY = os.getenv("FAUCET_PRIVKEY")
if not RAW_KEY:
    raise Exception("Missing FAUCET_PRIVKEY")

# WIF support
if len(RAW_KEY) != 64:

    MY_PRIVATE_KEY_HEX = wif_to_hex(
        RAW_KEY
    )
    
else:

    MY_PRIVATE_KEY_HEX = RAW_KEY

MY_ADDRESS = os.getenv("FAUCET_ADDRESS")

DISCORD_WEBHOOK = os.getenv(
    "DISCORD_WEBHOOK"
)

AMOUNT_TO_SEND = 0.01
DEFAULT_FEE = 10000

SATOSHI = 100000000

SIGHASH_ALL = 1

# =========================================================
# DATABASE
# =========================================================

def init_db():

    conn = sqlite3.connect("cooldowns.db")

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

def format_remaining(seconds):

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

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

def get_last_claim(address):

    conn = sqlite3.connect("cooldowns.db")

    c = conn.cursor()

    c.execute(
        "SELECT last_claim FROM users WHERE address=?",
        (address,)
    )

    row = c.fetchone()

    conn.close()

    return row[0] if row else 0

def set_last_claim(address):

    conn = sqlite3.connect("cooldowns.db")

    c = conn.cursor()

    c.execute(
        "REPLACE INTO users(address, last_claim) VALUES(?, ?)",
        (address, int(time.time()))
    )

    conn.commit()
    conn.close()

def get_last_ip_claim(ip):

    conn = sqlite3.connect("cooldowns.db")

    c = conn.cursor()

    c.execute(
        "SELECT last_claim FROM ip_claims WHERE ip=?",
        (ip,)
    )

    row = c.fetchone()

    conn.close()

    return row[0] if row else 0


def set_last_ip_claim(ip):

    conn = sqlite3.connect("cooldowns.db")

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

    conn = sqlite3.connect(
        "cooldowns.db"
    )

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
            now -
            data["created"]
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

# =========================================================
# HASH HELPERS
# =========================================================

def sha256(data):
    return hashlib.sha256(data).digest()

def hash256(data):
    return sha256(sha256(data))

def ripemd160(data):

    h = hashlib.new("ripemd160")

    h.update(data)

    return h.digest()

# =========================================================
# SERIALIZATION HELPERS
# =========================================================

def little_endian(hex_string):
    return bytes.fromhex(hex_string)[::-1]

def varint(i):

    if i < 0xfd:
        return struct.pack("<B", i)

    elif i <= 0xffff:
        return b"\xfd" + struct.pack("<H", i)

    elif i <= 0xffffffff:
        return b"\xfe" + struct.pack("<I", i)

    return b"\xff" + struct.pack("<Q", i)

# =========================================================
# KEYS
# =========================================================

def private_key_to_public_key(privkey_hex):

    sk = ecdsa.SigningKey.from_string(
        bytes.fromhex(privkey_hex),
        curve=ecdsa.SECP256k1
    )

    vk = sk.verifying_key

    point = vk.pubkey.point

    prefix = b"\x02" if point.y() % 2 == 0 else b"\x03"

    return prefix + point.x().to_bytes(32, "big")

def sign_digest(privkey_hex, digest):

    sk = ecdsa.SigningKey.from_string(
        bytes.fromhex(privkey_hex),
        curve=ecdsa.SECP256k1
    )

    sig = sk.sign_digest(
        digest,
        sigencode=ecdsa.util.sigencode_der_canonize
    )

    return sig

# =========================================================
# ADDRESS HELPERS
# =========================================================

def create_scriptpubkey(address):

    # =====================================================
    # SEGWIT (mwc1...)
    # =====================================================

    if address.startswith("mwc1"):

        hrp, data = bech32.bech32_decode(address)

        if hrp != "mwc":
            raise Exception("Invalid MWC bech32 address")

        decoded = bech32.convertbits(
            data[1:],
            5,
            8,
            False
        )

        witness_program = bytes(decoded)

        return (
            b"\x00" +
            bytes([len(witness_program)]) +
            witness_program
        )

    # =====================================================
    # LEGACY
    # =====================================================

    decoded = base58.b58decode(address)

    pubkey_hash = decoded[1:-4]

    return (
        b"\x76" +
        b"\xa9" +
        b"\x14" +
        pubkey_hash +
        b"\x88" +
        b"\xac"
    )

# =========================================================
# DISCORD WEBHOOKS
# =========================================================

def send_discord_webhook(
    title,
    description,
    color=0xF7931A,
    fields=None
):

    if not DISCORD_WEBHOOK:
        return

    try:

        payload = {

            "embeds": [

                {

                    "title":
                        title,

                    "description":
                        description,

                    "color":
                        color,

                    "fields":
                        fields or [],

                    "footer": {

                        "text":
                            "MinersWorldCoin Faucet"
                    },

                    "timestamp":
                        time.strftime(
                            "%Y-%m-%dT%H:%M:%SZ",
                            time.gmtime()
                        )
                }

            ]
        }

        requests.post(
            DISCORD_WEBHOOK,
            json=payload,
            timeout=5
        )

    except Exception as e:

        print(
            "WEBHOOK ERROR:",
            e
        )

# =========================================================
# API HELPERS
# =========================================================

def get_unspent_outputs(address):

    try:

        resp = requests.get(
            f"{API_BASE}/unspent/{address}",
            timeout=15
        )

        print("UTXO RESPONSE:", resp.text)

        if resp.status_code != 200:
            return []

        data = resp.json()

        # supports both:
        # { result: [...] }
        # or raw array

        if isinstance(data, list):
            return data

        return data.get("result", [])

    except Exception as e:

        print("UTXO ERROR:", e)

        return []


def broadcast_transaction(tx_hex):

    try:

        resp = requests.post(
            f"{API_BASE}/broadcast",
            data={
                "raw": tx_hex
            },
            timeout=15
        )

        print("BROADCAST RESPONSE:", resp.text)

        if resp.status_code != 200:

            print("BROADCAST STATUS:", resp.status_code)
            print("BROADCAST BODY:", resp.text)

            return None

        data = resp.json()

        if data.get("error"):
            print("NODE ERROR:", data["error"])

        return data.get("result")

    except Exception as e:

        print("BROADCAST ERROR:", e)

        return None
    
# =========================================================
# FAUCET STATS
# =========================================================

def get_faucet_balance():

    try:

        unspents = get_unspent_outputs(
            MY_ADDRESS
        )

        total = 0

        for u in unspents:

            value = u["value"]

            # explorer may return coins instead of sats
            if value < 1000000:
                value = int(value * SATOSHI)

            total += value

        return round(total / SATOSHI, 8)

    except Exception as e:

        print("BALANCE ERROR:", e)

        return 0

def get_total_claims():

    conn = sqlite3.connect("cooldowns.db")

    c = conn.cursor()

    c.execute(
        "SELECT COUNT(*) FROM claim_history"
    )

    total = c.fetchone()[0]

    conn.close()

    return total

def get_total_distributed():

    return round(
        get_total_claims() * AMOUNT_TO_SEND,
        8
    )

def get_faucet_status():

    try:

        unspents = get_unspent_outputs(
            MY_ADDRESS
        )

        if not unspents:

            return "Offline"

        return "Online"

    except Exception:

        return "Offline"


def get_last_updated():

    return int(time.time())


def get_treasury_stats():

    balance = get_faucet_balance()

    reward_count = int(
        balance / AMOUNT_TO_SEND
    ) if AMOUNT_TO_SEND > 0 else 0

    return {
        "balance": balance,
        "remaining_claims": reward_count
    }

def get_uptime():

    return int(
        time.time() - LAUNCH_DATE
    )

def get_recent_claims(limit=10):

    conn = sqlite3.connect("cooldowns.db")

    c = conn.cursor()

    c.execute("""
        SELECT address, timestamp
        FROM claim_history
        ORDER BY timestamp DESC
        LIMIT ?
    """, (limit,))

    rows = c.fetchall()

    conn.close()

    return [
        {
            "address": row[0],
            "timestamp": row[1]
        }
        for row in rows
    ]

def get_top_claimers(limit=10):

    conn = sqlite3.connect(
        "cooldowns.db"
    )

    c = conn.cursor()

    c.execute("""
        SELECT
            address,
            COUNT(*) as claims
        FROM claim_history
        GROUP BY address
        ORDER BY claims DESC
        LIMIT ?
    """, (limit,))

    rows = c.fetchall()

    conn.close()

    return [
        {
            "address": row[0],
            "claims": row[1]
        }
        for row in rows
    ]

# =========================================================
# NETWORK STATS
# =========================================================

def get_network_stats():

    try:

        info = requests.get(
            f"{API_BASE}/info",
            timeout=10
        ).json()

        mempool = requests.get(
            f"{API_BASE}/mempool",
            timeout=10
        ).json()

        result = info.get("result", {})
        mempool_result = mempool.get("result", {})

        return {

            "block_height":
                result.get("blocks", 0),

            "difficulty":
                round(
                    result.get("difficulty", 0),
                    8
                ),

            "hashrate":
                result.get("nethash", 0),

            "supply":
                round(
                    result.get("supply", 0)
                    / 100000000,
                    2
                ),

            "mempool_txs":
                mempool_result.get(
                    "size",
                    0
                )
        }

    except Exception as e:

        print(
            "NETWORK STATS ERROR:",
            e
        )

        return {
            "block_height": 0,
            "difficulty": 0,
            "hashrate": 0,
            "supply": 0,
            "mempool_txs": 0
        }

# =========================================================
# TX CREATION
# =========================================================

def create_unsigned_tx(unspent, to_address, amount, fee):

    txid = unspent["txid"]

    vout = unspent["index"]

    input_amount = unspent["value"]

    # some APIs return float coins instead of sats

    if input_amount < 1000000:
        input_amount = int(input_amount * SATOSHI)

    change = input_amount - amount - fee

    if change < 0:
        raise Exception("Insufficient faucet balance")

    version = struct.pack("<I", 1)

    # =====================================================
    # INPUT
    # =====================================================

    txid_bytes = little_endian(txid)

    vout_bytes = struct.pack("<I", vout)

    script_sig = b""

    sequence = bytes.fromhex("ffffffff")

    tx_input = (
        txid_bytes +
        vout_bytes +
        varint(len(script_sig)) +
        script_sig +
        sequence
    )

    # =====================================================
    # OUTPUTS
    # =====================================================

    outputs = []

    # recipient output

    recipient_script = create_scriptpubkey(
        to_address
    )

    recipient_output = (
        struct.pack("<Q", amount) +
        varint(len(recipient_script)) +
        recipient_script
    )

    outputs.append(recipient_output)

    # change output

    if change > 0:

        change_script = create_scriptpubkey(
            MY_ADDRESS
        )

        change_output = (
            struct.pack("<Q", change) +
            varint(len(change_script)) +
            change_script
        )

        outputs.append(change_output)

    raw_tx = (
        version +
        varint(1) +
        tx_input +
        varint(len(outputs)) +
        b"".join(outputs) +
        struct.pack("<I", 0)
    )

    return raw_tx

# =========================================================
# TX SIGNING
# =========================================================

def sign_tx(unsigned_tx, privkey_hex):

    pubkey = private_key_to_public_key(
        privkey_hex
    )

    script_pubkey = create_scriptpubkey(
        MY_ADDRESS
    )

    tx_for_sig = bytearray(unsigned_tx)

    version = tx_for_sig[0:4]

    txid = tx_for_sig[5:37]

    vout = tx_for_sig[37:41]

    sequence = tx_for_sig[42:46]

    outputs_and_locktime = tx_for_sig[46:]

    tx_input = (
        txid +
        vout +
        varint(len(script_pubkey)) +
        script_pubkey +
        sequence
    )

    signing_tx = (
        version +
        varint(1) +
        tx_input +
        outputs_and_locktime +
        struct.pack("<I", SIGHASH_ALL)
    )

    digest = hash256(signing_tx)

    signature = sign_digest(
        privkey_hex,
        digest
    )

    signature += bytes([SIGHASH_ALL])

    script_sig = (
        bytes([len(signature)]) +
        signature +
        bytes([len(pubkey)]) +
        pubkey
    )

    final_input = (
        txid +
        vout +
        varint(len(script_sig)) +
        script_sig +
        sequence
    )

    signed_tx = (
        version +
        varint(1) +
        final_input +
        outputs_and_locktime
    )

    return signed_tx.hex()

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/challenge")
@limiter.limit("25 per hour")
def challenge():
    cleanup_challenges()
    challenge = secrets.token_hex(16)
    active_challenges[
        challenge
    ] = {
        "created": int(time.time()),
        "difficulty": POW_DIFFICULTY
    }
    return jsonify({
        "challenge":
            challenge,
        "difficulty":
            POW_DIFFICULTY
    })

# =========================================================
# CLAIM ENDPOINT
# =========================================================
@app.route("/claim", methods=["POST"])
@limiter.limit("10 per hour")
def claim():
    try:
        data = request.json
        user_ip = request.headers.get(
            "X-Forwarded-For",
            request.remote_addr
        ).split(",")[0].strip()
        masked_ip = mask_ip(user_ip)
        challenge = data.get(
            "challenge"
        )
        nonce = data.get(
            "nonce"
        )
        if (
            not challenge
            or nonce is None
        ):
            return jsonify({
                "error":
                    "Missing mining proof"
            }), 400
        if challenge not in active_challenges:
            return jsonify({
                "error":
                    "Invalid challenge"
            }), 403
    
        challenge_data = active_challenges[
            challenge
        ]
        age = (
            time.time()
            - challenge_data[
                "created"
            ]
        )
        if age > CHALLENGE_EXPIRY:
            del active_challenges[
                challenge
            ]
            return jsonify({
                "error":
                    "Challenge expired"
            }), 403
        difficulty = challenge_data[
            "difficulty"
        ]
        if not verify_pow(
            challenge,
            nonce,
            difficulty
        ):
            send_discord_webhook(
                title="🚨 Invalid POW",
                description=
                    "A user submitted an invalid proof.",
                color=0xEF4444,
                fields=[
                    {
                        "name": "IP",
                        "value": request.remote_addr,
                        "inline": True
                    },
                    {
                        "name": "Challenge",
                        "value": challenge,
                        "inline": False
                    }
                ]
            )
            return jsonify({
                "error":
                    "Invalid proof of work"
            }), 403
    
        del active_challenges[
            challenge
        ]
        if not data:
            return jsonify({
                "error": "Invalid JSON"
            }), 400
        if data.get("fax_number"):
            send_discord_webhook(
                title="🚨 Honeypot Triggered",
                description=
                    "A bot filled the hidden field.",
                color=0xEF4444,
                fields=[

                    {
                        "name": "IP",
                        "value": masked_ip,
                        "inline": True
                    }
                ]
            )
            print(
                "HONEYPOT TRIGGERED"
            )
            return jsonify({
                "error": "Bot detected"
            }), 403
        user_address = data.get("address")
        if not user_address:
            return jsonify({
                "error": "Address required"
            }), 400

        # =================================================
        # COOLDOWN
        # =================================================
        last_claim = get_last_claim(
            user_address
        )
        now = int(time.time())
        if now - last_claim < COOLDOWN:
            remaining = COOLDOWN - (
                now - last_claim
            )
            remaining_text = format_remaining(
                remaining
            )
            send_discord_webhook(
                title="⏳ Address Cooldown",
                description=
                    "Address attempted claim during cooldown.",
                color=0xEAB308,
                fields=[
                    {
                        "name": "Address",
                        "value": user_address,
                        "inline": False
                    },
                    {
                        "name": "IP",
                        "value": masked_ip,
                        "inline": True
                    },
                    {
                        "name": "Remaining",
                        "value": remaining_text,
                        "inline": True
                    }
                ]
            )
            return jsonify({
                "error": "Cooldown active",
                "remaining": remaining
            }), 429
    
        last_ip = get_last_ip_claim(
            user_ip
        )
        if now - last_ip < COOLDOWN:
            remaining = COOLDOWN - (
                now - last_ip
            )
            send_discord_webhook(
                title="⏳ IP Cooldown",
                description=
                    "IP attempted claim during cooldown.",
                color=0xEAB308,
                fields=[
                    {
                        "name": "IP",
                        "value": masked_ip,
                        "inline": True
                    },
                    {
                        "name": "Remaining",
                        "value": remaining_text,
                        "inline": True
                    }
                ]
            )
            return jsonify({
                "error": "IP cooldown active",
                "remaining": remaining
            }), 429
        # =================================================
        # GET FAUCET UTXOS
        # =================================================

        unspents = get_unspent_outputs(
            MY_ADDRESS
        )

        if not unspents:

            return jsonify({
                "error": "No faucet UTXOs found"
            }), 500

        # =================================================
        # SELECT FIRST UTXO
        # =================================================

        unspent = unspents[0]

        amount = int(
            AMOUNT_TO_SEND * SATOSHI
        )

        fee = DEFAULT_FEE

        # =================================================
        # CREATE TX
        # =================================================

        unsigned_tx = create_unsigned_tx(
            unspent,
            user_address,
            amount,
            fee
        )

        # =================================================
        # SIGN TX
        # =================================================
        signed_tx = sign_tx(
            unsigned_tx,
            MY_PRIVATE_KEY_HEX
        )
        print("SIGNED TX:", signed_tx)

        # =================================================
        # BROADCAST
        # =================================================
        txid = broadcast_transaction(
            signed_tx
        )
        if not txid:
            return jsonify({
                "error": "Broadcast failed"
            }), 500

        # =================================================
        # SAVE COOLDOWN
        # =================================================
        set_last_claim(user_address)
        set_last_ip_claim(
            user_ip
        )
        log_claim(
            user_address
        )
        check_low_balance()
        send_discord_webhook(
            title="💰 Faucet Claim",
            description=
                "A faucet payout was sent.",
            color=0x22C55E,
            fields=[
                {
                    "name": "Address",
                    "value": user_address,
                    "inline": False
                },
                {
                    "name": "Amount",
                    "value": f"{AMOUNT_TO_SEND} MWC",
                    "inline": True
                },
                {
                    "name": "IP",
                    "value": masked_ip,
                    "inline": True
                },
                {
                    "name": "TXID",
                    "value": txid,
                    "inline": False
                }
            ]
        )
        return jsonify({
            "success": True,
            "txid": txid
        })

    except Exception as e:
        print("CLAIM ERROR:", e)
        send_discord_webhook(
            title="💥 Faucet Error",
            description=
                "Unhandled exception occurred.",
            color=0xDC2626,
            fields=[
                {
                    "name": "Error",
                    "value": str(e)[:1000],
                    "inline": False
                }
            ]
        )
        return jsonify({
            "error": str(e)
        }), 500
    
# =========================================================
# STATS ENDPOINT
# =========================================================
@app.route("/stats")
def stats():
    network = get_network_stats()
    treasury = get_treasury_stats()

    return jsonify({
        "success": True,
        "faucet_address":
            MY_ADDRESS,
        "balance":
            get_faucet_balance(),
        "reward":
            AMOUNT_TO_SEND,
        "cooldown":
            COOLDOWN,
        "uptime":
            get_uptime(),
        "total_claims":
            get_total_claims(),
        "total_distributed":
            get_total_distributed(),
        "recent_claims":
            get_recent_claims(),
        "top_claimers":
            get_top_claimers(),
        "network":
            network,
        "status":
            get_faucet_status(),
        "last_updated":
            get_last_updated(),
        "treasury":
            treasury
    })
# =========================================================
# RATE LIMIT ERROR HANDLER
# =========================================================
@app.errorhandler(429)
def ratelimit_handler(e):
    send_discord_webhook(
        title="🚨 Rate Limit Triggered",
        description=
            "A client exceeded limits.",
        color=0xEF4444,
        fields=[
            {
                "name": "IP",
                "value": request.remote_addr,
                "inline": True
            }
        ]
    )
    return jsonify({
        "error":
            "Too many requests. Please try again later."
    }), 429

def check_low_balance():
    global LOW_BALANCE_ALERT_SENT
    balance = get_faucet_balance()
    if balance <= 10 and not LOW_BALANCE_ALERT_SENT:
        send_discord_webhook(
            title="⚠ Faucet Balance Low",
            description=
                "Treasury running low.",
            color=0xEAB308,
            fields=[
                {
                    "name": "Balance",
                    "value": f"{balance} MWC",
                    "inline": True
                }
            ]
        )
        LOW_BALANCE_ALERT_SENT = True
    elif balance > 10:
        LOW_BALANCE_ALERT_SENT = False
# =========================================================
# MAIN
# =========================================================
if __name__ == "__main__":
    if not MY_PRIVATE_KEY_HEX:
        raise Exception(
            "Missing FAUCET_PRIVKEY"
        )
    if not MY_ADDRESS:
        raise Exception(
            "Missing FAUCET_ADDRESS"
        )
    send_discord_webhook(
        title="🟢 Faucet Started",
        description=
            "MinersWorldCoin Faucet is online.",
        color=0x22C55E,
        fields=[
            {
                "name": "Address",
                "value": MY_ADDRESS,
                "inline": False
            },
            {
                "name": "Reward",
                "value": f"{AMOUNT_TO_SEND} MWC",
                "inline": True
            }
        ]
    )

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )