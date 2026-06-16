import sqlite3
import time
import requests

from config import (
    API_BASE,
    MY_ADDRESS,
    AMOUNT_TO_SEND,
    SATOSHI,
    LAUNCH_DATE
)

from services.api import (
    get_unspent_outputs
)


DB_FILE = "cooldowns.db"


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

            if value < 1000000:
                value = int(
                    value * SATOSHI
                )

            total += value


        return round(
            total / SATOSHI,
            8
        )


    except Exception as e:

        print(
            "BALANCE ERROR:",
            e
        )

        return 0



def get_total_claims():

    conn = sqlite3.connect(
        DB_FILE
    )

    c = conn.cursor()


    c.execute(
        "SELECT COUNT(*) FROM claim_history"
    )


    total = c.fetchone()[0]


    conn.close()


    return total



def get_total_distributed():

    return round(
        get_total_claims()
        *
        AMOUNT_TO_SEND,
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

    return int(
        time.time()
    )



def get_treasury_stats():

    balance = get_faucet_balance()


    reward_count = int(
        balance /
        AMOUNT_TO_SEND
    )


    return {

        "balance":
            balance,

        "remaining_claims":
            reward_count
    }



def get_uptime():

    return int(
        time.time()
        -
        LAUNCH_DATE
    )



def get_recent_claims(
    limit=10
):

    conn = sqlite3.connect(
        DB_FILE
    )

    c = conn.cursor()


    c.execute(
        """
        SELECT address, timestamp
        FROM claim_history
        ORDER BY timestamp DESC
        LIMIT ?
        """,
        (
            limit,
        )
    )


    rows = c.fetchall()


    conn.close()


    return [

        {
            "address":
                row[0],

            "timestamp":
                row[1]
        }

        for row in rows
    ]



def get_top_claimers(
    limit=10
):

    conn = sqlite3.connect(
        DB_FILE
    )

    c = conn.cursor()


    c.execute(
        """
        SELECT
            address,
            COUNT(*) as claims
        FROM claim_history
        GROUP BY address
        ORDER BY claims DESC
        LIMIT ?
        """,
        (
            limit,
        )
    )


    rows = c.fetchall()


    conn.close()


    return [

        {
            "address":
                row[0],

            "claims":
                row[1]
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


        result = info.get(
            "result",
            {}
        )

        mempool_result = mempool.get(
            "result",
            {}
        )


        return {


            "block_height":
                result.get(
                    "blocks",
                    0
                ),


            "difficulty":
                round(
                    result.get(
                        "difficulty",
                        0
                    ),
                    8
                ),


            "hashrate":
                result.get(
                    "nethash",
                    0
                ),


            "supply":
                round(
                    result.get(
                        "supply",
                        0
                    )
                    /
                    SATOSHI,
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