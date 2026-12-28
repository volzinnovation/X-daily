"""Rebuild all three artifacts using Clang's assembler and Python 3."""
import hashlib
from pathlib import Path
from struct import pack, unpack_from
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "bin"


def assemble(source, arch="aarch64"):
    # Use the same intermediate object format on macOS and Linux. Each source
    # supplies a single self-contained text section with no link-time fixups.
    with tempfile.TemporaryDirectory() as work:
        obj = Path(work) / "code.o"
        subprocess.run(["clang", "-target", arch + "-linux-gnu", "-c",
                        ROOT / source, "-o", obj], check=True)
        data = obj.read_bytes()
    if not data.startswith(b"\x7fELF\x02\x01"):
        raise ValueError("Expected a little-endian ELF64 object")
    offset, = unpack_from("<Q", data, 40)
    size, count = unpack_from("<HH", data, 58)
    sections = [unpack_from("<IIQQQQ", data, offset + i * size) for i in range(count)]
    if any(s[1] in (4, 9) for s in sections):
        raise ValueError(f"{source} has unresolved relocations")
    start, length = next(s[4:] for s in sections if s[1] == 1 and s[2] & 4)
    return data[start:start + length]


def macho(code):
    """Wrap the entry point in a one-page Mach-O with an ad hoc signature."""
    base, page = 1 << 32, 1 << 14
    ident = b"p\0"
    cd_size = 88 + len(ident) + 32
    sig_size = 20 + cd_size

    def segment(name, addr, size, offset, length, prot):
        return pack("<II16sQQQQIIII", 25, 72, name, addr, size, offset, length,
                    prot, prot, 0, 0)

    commands = [
        segment(b"__PAGEZERO", 0, base, 0, 0, 0),
        segment(b"__TEXT", base, page, 0, page, 5),
        segment(b"__LINKEDIT", base + page, page, page, sig_size, 1),
        pack("<III20s", 14, 32, 12, b"/usr/lib/dyld"),
        pack("<6I", 50, 24, 1, 0xb0000, 0xb0000, 0),  # macOS 11
        pack("<4I", 29, 16, page, sig_size),           # LC_CODE_SIGNATURE
    ]
    offset = 32 + sum(map(len, commands)) + 24
    commands.append(pack("<IIQQ", 0x80000028, 24, offset, 0))  # LC_MAIN
    header = pack("<8I", 0xfeedfacf, 0x100000c, 0, 2, len(commands),
                  offset - 32, 0x200085, 0)
    image = header + b"".join(commands) + code
    if len(image) > page:
        raise ValueError(f"Code must fit within {page - offset} bytes")
    image = image.ljust(page, b"\0")

    # Linker-signed CodeDirectory v0x20400 with one SHA-256 page hash.
    directory = pack(">9I4B16xQQQQ", 0xfade0c02, cd_size, 0x20400, 0x20002,
                     88 + len(ident), 88, 0, 1, page, 32, 2, 0, 14,
                     0, 0, page, 1)
    superblob = pack(">5I", 0xfade0cc0, sig_size, 1, 0, 20)
    return image + superblob + directory + ident + hashlib.sha256(image).digest()


def save(name, data, mode=0o755):
    # Atomic replacement also avoids stale signatures in the macOS kernel.
    BIN.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=BIN, delete=False) as out:
        out.write(data)
    path = Path(out.name)
    path.chmod(mode)
    path.replace(BIN / name)
    print(f"{len(data):5} bytes  bin/{name}")


if __name__ == "__main__":
    core = assemble("arm64.S")
    mac = assemble("mac.S")
    if not mac.endswith(core):
        raise ValueError("Mac executable must embed the exact arm64 core")
    save("digit-arm64.bin", core, 0o644)
    save("digit-macos-arm64", macho(mac))
    save("digit-linux-x86_64", assemble("linux.S", "x86_64"))
