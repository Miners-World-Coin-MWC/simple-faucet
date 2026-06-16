import requests

from config import API_BASE

# =========================================================
# API HELPERS
# =========================================================
def get_unspent_outputs(address):
    try:
        resp = requests.get(
            f"{API_BASE}/unspent/{address}",
            timeout=15
        )

        print(
            "UTXO RESPONSE:",
            resp.text
        )

        if resp.status_code != 200:
            return []

        data = resp.json()

        # supports:
        # { result: [...] }
        # or raw array

        if isinstance(data, list):
            return data

        return data.get(
            "result",
            []
        )

    except Exception as e:
        print(
            "UTXO ERROR:",
            e
        )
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

        print(
            "BROADCAST RESPONSE:",
            resp.text
        )

        if resp.status_code != 200:
            print(
                "BROADCAST STATUS:",
                resp.status_code
            )
            print(
                "BROADCAST BODY:",
                resp.text
            )

            return None

        data = resp.json()
        if data.get("error"):
            print(
                "NODE ERROR:",
                data["error"]
            )

        return data.get(
            "result"
        )

    except Exception as e:
        print(
            "BROADCAST ERROR:",
            e
        )

        return None