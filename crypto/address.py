import base58
import bech32



def create_scriptpubkey(address):


    # =====================================================
    # SEGWIT (mwc1...)
    # =====================================================

    if address.startswith("mwc1"):


        hrp, data = bech32.bech32_decode(
            address
        )


        if hrp != "mwc":

            raise Exception(
                "Invalid MWC bech32 address"
            )


        decoded = bech32.convertbits(
            data[1:],
            5,
            8,
            False
        )


        witness_program = bytes(
            decoded
        )


        return (
            b"\x00" +
            bytes(
                [len(witness_program)]
            ) +
            witness_program
        )


    # =====================================================
    # LEGACY
    # =====================================================

    decoded = base58.b58decode(
        address
    )


    pubkey_hash = decoded[1:-4]


    return (
        b"\x76" +
        b"\xa9" +
        b"\x14" +
        pubkey_hash +
        b"\x88" +
        b"\xac"
    )