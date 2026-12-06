"""Reproduce chain and L-tree examples in docs/hash-based-pqc/XMSS.md.

Independent teaching implementation of RFC 8391 sections 2.5, 3.1.2,
4.1.4, 4.1.5, and 5.1. Fixed public fixtures; not an XMSS signer.
Run: python3 scripts/xmss_walkthrough.py
"""

from hashlib import sha256
from struct import pack

N = 32
W = 16


def address(kind, leaf=0, chain=0, step=0, height=0, index=0):
    """Eight uint32 words, with layer and tree both zero for single-tree XMSS."""
    if kind == 0:
        fields = (leaf, chain, step)
    elif kind == 1:
        fields = (leaf, height, index)
    elif kind == 2:
        fields = (0, height, index)
    else:
        raise ValueError("Unknown address type")
    return (0, 0, 0, kind, *fields, 0)


def derive(seed, addr, selector):
    encoded = pack(">8I", *addr[:-1], selector)
    return sha256((3).to_bytes(N, "big") + seed + encoded).digest()


def xor(left, right):
    if len(left) != len(right):
        raise ValueError("XOR inputs must have equal length")
    return bytes(a ^ b for a, b in zip(left, right))


def chain(value, start, steps, seed, leaf, number):
    if start < 0 or steps < 0 or start + steps > W - 1:
        raise ValueError("Chain interval exceeds positions 0 through 15")
    for step in range(start, start + steps):
        addr = address(0, leaf=leaf, chain=number, step=step)
        key = derive(seed, addr, 0)
        mask = derive(seed, addr, 1)
        value = sha256(bytes(N) + key + xor(value, mask)).digest()
    return value


def rand_hash(left, right, seed, addr):
    key = derive(seed, addr, 0)
    masked = xor(left, derive(seed, addr, 1)) + xor(right, derive(seed, addr, 2))
    return sha256((1).to_bytes(N, "big") + key + masked).digest()


def ltree(endpoints, seed, leaf):
    nodes = list(endpoints)
    if not nodes:
        raise ValueError("L-tree needs at least one input")
    widths = [len(nodes)]
    height = hashes = 0
    while len(nodes) > 1:
        parents = [
            rand_hash(nodes[2 * j], nodes[2 * j + 1], seed,
                      address(1, leaf=leaf, height=height, index=j))
            for j in range(len(nodes) // 2)
        ]
        hashes += len(parents)
        if len(nodes) % 2:
            parents.append(nodes[-1])
        nodes = parents
        widths.append(len(nodes))
        height += 1
    return nodes[0], widths, hashes


def main():
    seed = bytes(range(N))
    secret_fixture = sha256(b"XMSS teaching chain start; public fixture").digest()
    endpoint = chain(secret_fixture, 0, 15, seed, leaf=2, number=3)

    for digit in range(W):
        signature_element = chain(secret_fixture, 0, digit, seed, leaf=2, number=3)
        recovered = chain(signature_element, digit, 15 - digit, seed, leaf=2, number=3)
        assert recovered == endpoint, digit
    print("Chain split points checked: 16")

    signature_element = chain(secret_fixture, 0, 10, seed, leaf=2, number=3)
    assert chain(signature_element, 0, 5, seed, leaf=2, number=3) != endpoint
    assert chain(signature_element, 10, 5, seed, leaf=3, number=3) != endpoint
    print("Wrong step and wrong OTS address detected")

    encoded = pack(">8I", *address(0, leaf=2, chain=3, step=10))
    assert encoded.hex() == "0000000000000000000000000000000000000002000000030000000a00000000"
    print(f"Chain key address: {encoded.hex()}")

    # The L-tree accepts an endpoint vector. These synthetic inputs isolate
    # its structure; they are not claimed to be a full WOTS+ public key.
    endpoints = [sha256(b"L-tree fixture" + j.to_bytes(4, "big")).digest() for j in range(67)]
    p0, p1, p2, p3, p4 = endpoints[:5]
    u0 = rand_hash(p0, p1, seed, address(1, leaf=2, height=0, index=0))
    u1 = rand_hash(p2, p3, seed, address(1, leaf=2, height=0, index=1))
    v0 = rand_hash(u0, u1, seed, address(1, leaf=2, height=1, index=0))
    expected = rand_hash(v0, p4, seed, address(1, leaf=2, height=2, index=0))
    leaf, widths, count = ltree(endpoints[:5], seed, leaf=2)
    assert leaf == expected
    assert widths == [5, 3, 2, 1] and count == 4
    assert ltree([p0], seed, leaf=2) == (p0, [1], 0)

    _, widths, count = ltree(endpoints, seed, leaf=2)
    assert widths == [67, 34, 17, 9, 5, 3, 2, 1] and count == 66
    print(f"L-tree widths: {widths}; hashes: {count}")

    # Derive lengths with integer arithmetic; checksum max is 64 * 15 = 960.
    len1 = 8 * N // 4
    len2 = 0
    maximum_checksum = len1 * (W - 1)
    while maximum_checksum:
        len2 += 1
        maximum_checksum //= W
    assert (len1, len2) == (64, 3)
    sizes = {h: 4 + N * (1 + len1 + len2 + h) for h in (10, 16, 20)}
    assert sizes == {10: 2500, 16: 2692, 20: 2820}
    print(f"Signature bytes: {sizes}")


if __name__ == "__main__":
    main()
