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

from config import *
from database import (
    format_remaining,
    mask_ip,
    get_last_claim,
    set_last_claim,
    get_last_ip_claim,
    set_last_ip_claim,
    log_claim,
    verify_pow,
    cleanup_challenges
)
from crypto.hashing import (
    sha256,
    hash256,
    ripemd160,
    little_endian,
    varint
)
from crypto.keys import (
    private_key_to_public_key,
    sign_digest
)
from crypto.address import (
    create_scriptpubkey
)
from services.api import (
    get_unspent_outputs,
    broadcast_transaction
)
from crypto.transaction import (
    create_unsigned_tx,
    sign_tx
)
from services.stats import (
    get_faucet_balance,
    get_total_claims,
    get_total_distributed,
    get_faucet_status,
    get_last_updated,
    get_treasury_stats,
    get_uptime,
    get_recent_claims,
    get_top_claimers,
    get_network_stats
)
from notifications import send_discord_webhook
from flask import Flask, request, jsonify, render_template
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)

limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["100 per hour"]
)    
    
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