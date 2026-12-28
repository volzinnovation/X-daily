# A 469-byte MNIST classifier

This is a translation of [Miles Cranmer’s NumPy classifier](https://x.com/MilesCranmer/status/2137236204248764563). Each executable contains the full classifier and all 57 seed bytes. Neither needs Python, NumPy, a model file or a math library.

| File | Bytes | Interface |
| --- | ---: | --- |
| [Linux x86-64](bin/digit-linux-x86_64) | 469 | Reads one image, writes one ASCII digit |
| [macOS Apple Silicon](bin/digit-macos-arm64) | 16,526 | Reads consecutive images, writes one digit per line |
| [Raw ARM64 function](bin/digit-arm64.bin) | 585 | Callable machine code with the signature `int digit(const unsigned char *image)` |
| [Python](digit.py) | 2,279 | Same stream format as macOS, or call `digit(image)` with 784 bytes |

## Run

Pass a **28×28 image as 784 unsigned bytes**, left to right and top to bottom. Use light strokes on a dark background, with 0 for black and 255 for white. Omit file headers. From this directory, choose the command for your platform.

```sh
./bin/digit-macos-arm64 < image.raw
./bin/digit-linux-x86_64 < image.raw
python3 digit.py < image.raw
```

For a quick test, this draws a narrow 1 and prints its prediction on a Mac.

```sh
python3 -c 'import sys; sys.stdout.buffer.write(bytes(255*(x==14 and 5<=y<=22) for y in range(28) for x in range(28)))' | ./bin/digit-macos-arm64
```

The Linux executable minimizes file size. Use a regular file for input. It issues one read and exits without output on a short read, which can occur with a pipe. It reuses ELF header space for instructions and Fourier constants. Tools such as `file` can report a corrupted section header size. The executable uses the loadable segment and has no section table.

The Mac executable uses Darwin system calls and the system loader with no linked libraries. Its 16 KiB page includes the headers, a 108-byte I/O loop, the ARM64 function and padding. An ad hoc signature adds 142 bytes. The raw function starts at byte zero, expects the image address in `x0`, uses 64 KiB of stack and returns 0–9 in `w0`. It needs a caller.

## How it fits

- Both assembly implementations compute twice each gradient to keep the one-sided and centered differences exact in integers. They multiply the six resulting planes by the input and double the interior columns for the real inverse transform.
- Only 57 real outputs of the inverse FFT enter the classifier. The code evaluates those projections directly. The transform lengths 3, 2, 28 and 54 share a common period of 756. ARM64 generates a cosine table from one constant. x86-64 uses the x87 cosine instruction.
- The pasted hashtag link contributes the two bytes `#p`. Raising each of the 57 bytes to powers 11 through 20 with signed 64-bit wraparound reconstructs the 570 weights. The first minimum wins.
- [digit.py](digit.py) follows the supplied Python example. It folds the Fourier projections into the weights once at startup and skips black pixels. Classification uses only Python built-ins.

## Rebuild and verify

`python3 build.py` rebuilds all three binaries using Clang and the Python standard library. The assembly sources are [linux.S](linux.S), [arm64.S](arm64.S) and [mac.S](mac.S).

[verify.py](verify.py) needs NumPy for the original expression. It checks the Python implementation and the executable for the current host against constant images, edge cases and random images. To repeat the full test, put the compressed [test images](https://storage.googleapis.com/cvdf-datasets/mnist/t10k-images-idx3-ubyte.gz) and [test labels](https://storage.googleapis.com/cvdf-datasets/mnist/t10k-labels-idx1-ubyte.gz) in the same directory.

```sh
python3 verify.py
python3 verify.py --mnist /path/to/mnist
```

All three implementations matched NumPy on all 10,000 MNIST test images and all 44 synthetic inputs. They classified 9,511 test images correctly (95.11%). The Mac executable ran on Apple Silicon. The Linux executable ran under [Blink](https://github.com/jart/blink) 1.1.0 emulation. The translations change floating-point evaluation order, so an input with nearly tied scores could give a different result.
