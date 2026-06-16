import hashlib
import struct


# =========================================================
# HASH HELPERS
# =========================================================

def sha256(data):

    return hashlib.sha256(
        data
    ).digest()



def hash256(data):

    return sha256(
        sha256(data)
    )



def ripemd160(data):

    h = hashlib.new(
        "ripemd160"
    )

    h.update(data)

    return h.digest()



# =========================================================
# SERIALIZATION HELPERS
# =========================================================

def little_endian(hex_string):

    return bytes.fromhex(
        hex_string
    )[::-1]



def varint(i):

    if i < 0xfd:

        return struct.pack(
            "<B",
            i
        )


    elif i <= 0xffff:

        return (
            b"\xfd" +
            struct.pack(
                "<H",
                i
            )
        )


    elif i <= 0xffffffff:

        return (
            b"\xfe" +
            struct.pack(
                "<I",
                i
            )
        )


    return (
        b"\xff" +
        struct.pack(
            "<Q",
            i
        )
    )