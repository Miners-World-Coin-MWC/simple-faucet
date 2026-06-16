import struct

from config import (
    MY_ADDRESS,
    SATOSHI,
    SIGHASH_ALL
)
from crypto.hashing import (
    little_endian,
    varint,
    hash256
)
from crypto.keys import (
    private_key_to_public_key,
    sign_digest
)
from crypto.address import (
    create_scriptpubkey
)

# =========================================================
# TX CREATION
# =========================================================
def create_unsigned_tx(
    unspent,
    to_address,
    amount,
    fee
):
    txid = unspent["txid"]
    vout = unspent["index"]
    input_amount = unspent["value"]

    # some APIs return coins instead of sats
    if input_amount < 1000000:
        input_amount = int(
            input_amount * SATOSHI
        )

    change = (
        input_amount
        -
        amount
        -
        fee
    )

    if change < 0:
        raise Exception(
            "Insufficient faucet balance"
        )

    version = struct.pack(
        "<I",
        1
    )

    # =====================================================
    # INPUT
    # =====================================================
    txid_bytes = little_endian(
        txid
    )

    vout_bytes = struct.pack(
        "<I",
        vout
    )

    script_sig = b""
    sequence = bytes.fromhex(
        "ffffffff"
    )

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
    recipient_script = create_scriptpubkey(
        to_address
    )

    recipient_output = (
        struct.pack(
            "<Q",
            amount
        )
        +
        varint(
            len(recipient_script)
        )
        +
        recipient_script
    )

    outputs.append(
        recipient_output
    )

    # change output
    if change > 0:
        change_script = create_scriptpubkey(
            MY_ADDRESS
        )

        change_output = (
            struct.pack(
                "<Q",
                change
            )
            +
            varint(
                len(change_script)
            )
            +
            change_script
        )

        outputs.append(
            change_output
        )

    raw_tx = (
        version
        +
        varint(1)
        +
        tx_input
        +
        varint(len(outputs))
        +
        b"".join(outputs)
        +
        struct.pack("<I",0)
    )

    return raw_tx

# =========================================================
# TX SIGNING
# =========================================================
def sign_tx(
    unsigned_tx,
    privkey_hex
):
    pubkey = private_key_to_public_key(
        privkey_hex
    )

    script_pubkey = create_scriptpubkey(
        MY_ADDRESS
    )

    tx_for_sig = bytearray(
        unsigned_tx
    )

    version = tx_for_sig[0:4]
    txid = tx_for_sig[5:37]
    vout = tx_for_sig[37:41]
    sequence = tx_for_sig[42:46]
    outputs_and_locktime = tx_for_sig[46:]

    tx_input = (
        txid
        +
        vout
        +
        varint(
            len(script_pubkey)
        )
        +
        script_pubkey
        +
        sequence
    )

    signing_tx = (
        version
        +
        varint(1)
        +
        tx_input
        +
        outputs_and_locktime
        +
        struct.pack(
            "<I",
            SIGHASH_ALL
        )
    )

    digest = hash256(
        signing_tx
    )

    signature = sign_digest(
        privkey_hex,
        digest
    )

    signature += bytes(
        [SIGHASH_ALL]
    )

    script_sig = (
        bytes(
            [len(signature)]
        )
        +
        signature
        +
        bytes(
            [len(pubkey)]
        )
        +
        pubkey
    )

    final_input = (
        txid
        +
        vout
        +
        varint(
            len(script_sig)
        )
        +
        script_sig
        +
        sequence
    )

    signed_tx = (
        version
        +
        varint(1)
        +
        final_input
        +
        outputs_and_locktime
    )

    return signed_tx.hex()