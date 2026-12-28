"""Check the local implementations against the supplied NumPy classifier."""
import argparse
import gzip
from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent


def reference(image):
    X = np.frombuffer(image, dtype=np.uint8).reshape(28, 28)
    d = np.gradient
    weights = [*b"+0GZe1hI-YUmra./_J&UyWxx=xq3f+2_e|#p&fw&0 &SsG-R.b%]Ho@9P"] ** np.c_[11:21]
    return np.argmin(weights @ np.fft.irfftn(X * d(d(X))).T[:, :3].flat[:57])


def probes():
    yield bytes(784)
    yield bytes([255]) * 784
    for i in [0, 27, 756, 783, 15, 420, 447, 771, 29, 406]:
        image = bytearray(784)
        image[i] = 255
        yield bytes(image)
    rng = np.random.default_rng(42)
    for _ in range(32):
        yield rng.bytes(784)


def check(name, actual, expected):
    if actual != expected:
        first = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                     min(len(actual), len(expected)))
        raise ValueError(f"{name} differs at image {first}: "
                         f"got {actual[first:first+1]!r}, expected {expected[first:first+1]!r}")
    print(f"{name} matched all {len(expected)} predictions")


def check_images(images):
    expected = bytes(48 + int(reference(x)) for x in images)
    commands = [("Python", [sys.executable, HERE / "digit.py"])]
    machine = platform.system(), platform.machine()
    if machine == ("Darwin", "arm64"):
        commands.append(("macOS", [HERE / "bin/digit-macos-arm64"]))
    if machine == ("Linux", "x86_64"):
        linux = HERE / "bin/digit-linux-x86_64"
        # The size-optimized ELF expects one complete record in a single read.
        with tempfile.TemporaryFile() as frames:
            frames.write(b"".join(images))
            frames.seek(0)
            actual = b"".join(subprocess.check_output([linux], stdin=frames) for _ in images)
        check("Linux", actual, expected)
    for name, cmd in commands:
        output = subprocess.check_output(cmd, input=b"".join(images))
        check(name, b"".join(output.splitlines()), expected)
        # Give the reader an opportunity to receive a short first chunk.
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            proc.stdin.write(images[2][:100])
            proc.stdin.flush()
            time.sleep(0.05)
            output, _ = proc.communicate(images[2][100:] + images[3], timeout=10)
            if proc.returncode or output != b"".join(bytes([d, 10]) for d in expected[2:4]):
                raise ValueError(f"{name} failed to read a fragmented image")
        bad = subprocess.run(cmd, input=images[0] + b"\0", capture_output=True)
        if not bad.returncode or bad.stdout != expected[:1] + b"\n":
            raise ValueError(f"{name} failed to reject a partial final image")
    return expected


def mnist(path):
    with gzip.open(path / "t10k-images-idx3-ubyte.gz") as f:
        if struct.unpack(">4I", f.read(16)) != (2051, 10000, 28, 28):
            raise ValueError("Unexpected MNIST image header")
        images = [f.read(784) for _ in range(10000)]
    with gzip.open(path / "t10k-labels-idx1-ubyte.gz") as f:
        if struct.unpack(">2I", f.read(8)) != (2049, 10000):
            raise ValueError("Unexpected MNIST label header")
        labels = f.read()
    if len(labels) != len(images) or len(images[-1]) != 784:
        raise ValueError("Incomplete MNIST dataset")
    expected = check_images(images)
    correct = sum(p == y + 48 for p, y in zip(expected, labels))
    print(f"{correct}/{len(images)} correct ({correct / len(images):.2%})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mnist", type=Path, help="directory with the two t10k .gz files")
    args = parser.parse_args()
    check_images(list(probes()))
    if args.mnist:
        mnist(args.mnist)
