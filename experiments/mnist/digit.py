"""Classify 28×28 raw grayscale images using only Python's built-ins."""

SEEDS = b"+0GZe1hI-YUmra./_J&UyWxx=xq3f+2_e|#p&fw&0 &SsG-R.b%]Ho@9P"
M = 2**63


def _weights():
    # NumPy's signed 64-bit powers wrap before the matrix product.
    rows = [[(b**n + M) % (2 * M) - M for b in SEEDS] for n in range(11, 21)]
    # Fold all 57 inverse Fourier coefficients into each digit's weights.
    # 756 is the least common multiple of the transform lengths 54, 28, 3, 2.
    cosine = [(1j ** (p / 189)).real for p in range(756)]
    weights = [[] for _ in rows]
    for i in range(784):
        y, x = divmod(i, 28)
        for k in range(6):
            basis = [
                cosine[(14 * x * (j // 18) + 27 * y * (j // 6 % 3)
                        + 252 * k * j + 378 * (k // 3) * (j // 3)) % 756]
                for j in range(57)
            ]
            for w, row in zip(weights, rows):
                w.append(sum(b * c for b, c in zip(row, basis)))
    return weights


W = _weights()


def digit(x):
    """Return the predicted digit for 784 row-major bytes, light ink on black."""
    if len(x) != 784:
        raise ValueError("expected 784 bytes")

    def g(i, stride, inner=0):
        # Twice the gradient, with one-sided differences at the edges.
        j = i // stride % 28
        a = i - stride if j else i
        b = i + stride if j < 27 else i
        diff = g(b, inner) - g(a, inner) if inner else x[b] - x[a]
        return 2 * diff if j in (0, 27) else diff

    terms = []
    for i, pixel in enumerate(x):
        if not pixel:
            continue
        # The real inverse transform doubles all but the first and last columns.
        scale = pixel if i % 28 in (0, 27) else 2 * pixel
        cross = 2 * (g(i, 1) - g(i, 28))
        for k, stride in ((0, 28), (3, 1)):
            for offset, value in enumerate((cross, g(i, 28, stride), g(i, 1, stride))):
                if value:
                    terms.append((6 * i + k + offset, scale * value))
    return min(range(10), key=lambda d: sum(W[d][j] * v for j, v in terms))


if __name__ == "__main__":
    import sys

    while image := sys.stdin.buffer.read(784):
        if len(image) != 784:
            sys.exit("truncated image (expected 784 bytes)")
        print(digit(image))
