import ecdsa


def private_key_to_public_key(privkey_hex):

    sk = ecdsa.SigningKey.from_string(
        bytes.fromhex(privkey_hex),
        curve=ecdsa.SECP256k1
    )

    vk = sk.verifying_key

    point = vk.pubkey.point

    prefix = (
        b"\x02"
        if point.y() % 2 == 0
        else b"\x03"
    )

    return (
        prefix +
        point.x().to_bytes(
            32,
            "big"
        )
    )



def sign_digest(privkey_hex, digest):

    sk = ecdsa.SigningKey.from_string(
        bytes.fromhex(privkey_hex),
        curve=ecdsa.SECP256k1
    )


    return sk.sign_digest(
        digest,
        sigencode=ecdsa.util.sigencode_der_canonize
    )