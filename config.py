import os
import base58

from dotenv import load_dotenv

load_dotenv()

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
# WALLET CONFIG
# =========================================================
RAW_KEY = os.getenv(
    "FAUCET_PRIVKEY"
)
if not RAW_KEY:
    raise Exception(
        "Missing FAUCET_PRIVKEY"
    )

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

# WIF support
if len(RAW_KEY) != 64:
    MY_PRIVATE_KEY_HEX = wif_to_hex(
        RAW_KEY
    )
else:
    MY_PRIVATE_KEY_HEX = RAW_KEY

MY_ADDRESS = os.getenv(
    "FAUCET_ADDRESS"
)
if not MY_ADDRESS:
    raise Exception(
        "Missing FAUCET_ADDRESS"
    )

DISCORD_WEBHOOK = os.getenv(
    "DISCORD_WEBHOOK"
)

# =========================================================
# PAYMENT CONFIG
# =========================================================
AMOUNT_TO_SEND = 0.01
DEFAULT_FEE = 10000
SATOSHI = 100000000
SIGHASH_ALL = 1