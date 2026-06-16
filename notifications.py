import time
import requests

from config import DISCORD_WEBHOOK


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