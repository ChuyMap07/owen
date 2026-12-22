"""Código QR mínimo, en Python puro, para vincular el teléfono sin copiar códigos a mano.

Sólo la versión 4 con corrección L (33 × 33 módulos, hasta 78 bytes): basta para «https://t.me/<bot>?start=<código>».
"""

SIZE = 33
_DATA, _ECC, LIMIT = 80, 20, 78


def _tables():
    exp, log, x = [0] * 512, [0] * 256, 1
    for i in range(255):
        exp[i], log[x] = x, i
        x = x << 1 ^ (0x11D if x & 0x80 else 0)
    exp[255:510] = exp[:255]
    return exp, log


def _codewords(data):
    bits = "0100" + format(len(data), "08b") + "".join(format(b, "08b") for b in data) + "0000"
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)][:_DATA]
    words += [(0xEC, 0x11)[i % 2] for i in range(_DATA - len(words))]
    exp, log = _tables()
    gen = [1]
    for i in range(_ECC):           # producto de (x + α^i)
        out = gen + [0]
        for j, c in enumerate(gen):
            if c:
                out[j + 1] ^= exp[log[c] + i]
        gen = out
    rest = words + [0] * _ECC
    for i in range(_DATA):
        if rest[i]:
            for j, g in enumerate(gen):
                rest[i + j] ^= exp[log[rest[i]] + log[g]] if j else 0
    return words + rest[_DATA:]


def matrix(text):
    """Filas de True (negro) y False (blanco), sin el margen blanco de 4 módulos."""
    data = text.encode("ascii")
    if len(data) > LIMIT:
        raise ValueError("Texto demasiado largo para el código QR.")
    grid = [[None] * SIZE for _ in range(SIZE)]

    def square(row, col, rings, size):
        for r in range(-1, size + 1):
            for c in range(-1, size + 1):
                if 0 <= row + r < SIZE and 0 <= col + c < SIZE:
                    ring = min(r, c, size - 1 - r, size - 1 - c)
                    grid[row + r][col + c] = ring in rings
    for corner in ((0, 0), (0, SIZE - 7), (SIZE - 7, 0)):
        square(corner[0], corner[1], (0, 2, 3), 7)
    for r in range(5):              # patrón de alineación centrado en (26, 26)
        for c in range(5):
            grid[24 + r][24 + c] = min(r, c, 4 - r, 4 - c) != 1
    for i in range(8, SIZE - 8):
        grid[6][i] = grid[i][6] = i % 2 == 0
    grid[SIZE - 8][8] = True
    fmt = 0b01 << 3                 # corrección L, máscara 0
    rem = fmt << 10
    for i in range(4, -1, -1):
        if rem >> (i + 10) & 1:
            rem ^= 0x537 << i
    fmt = (fmt << 10 | rem) ^ 0x5412
    first = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8),
             (2, 8), (1, 8), (0, 8)]
    second = [(SIZE - 1 - i, 8) for i in range(7)] + [(8, SIZE - 8 + i) for i in range(8)]
    for i in range(15):
        bit = bool(fmt >> (14 - i) & 1)
        for r, c in (first[i], second[i]):
            grid[r][c] = bit
    stream = "".join(format(w, "08b") for w in _codewords(data)) + "0" * 7
    n, up, col = 0, True, SIZE - 1
    while col > 0:
        if col == 6:
            col -= 1
        for r in range(SIZE - 1, -1, -1) if up else range(SIZE):
            for c in (col, col - 1):
                if grid[r][c] is None:
                    grid[r][c] = (stream[n] == "1") != ((r + c) % 2 == 0)
                    n += 1
        up, col = not up, col - 2
    return grid
