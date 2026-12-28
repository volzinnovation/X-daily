// int digit(const unsigned char image[784])
// Self-contained AArch64 leaf function. All scratch space is on the stack.
.text
.globl _digit
_digit:
Ldigit:
    sub sp, sp, #16, lsl #12
    add x1, sp, #8, lsl #12
    mov x2, x1
    mov w3, #784
    mov w4, #28

// Place 32-bit X, d(X), d(d(X)) consecutively in the upper 32 KiB.
    mov w5, #0
Lexpand:
    ldrb w6, [x0, x5]
    str w6, [x2], #4
    add w5, w5, #1
    cmp w5, w3
    b.ne Lexpand

// Strides 28,1 then 784,28,1. The stride-784 axis has length two.
// Double each gradient to keep centered differences exact in integers.
    mov w5, w4
Lspatial:
    mov w7, #27
Laxis:
    mov w6, #0
Ldiff:
    udiv w8, w6, w5
    udiv w9, w8, w4
    msub w8, w9, w4, w8
    sub w9, w6, w5
    add w10, w6, w5
    cmp w8, #0
    csel w9, w6, w9, eq
    cmp w8, w7
    csel w10, w6, w10, eq
    ldr w11, [x1, x9, lsl #2]
    ldr w12, [x1, x10, lsl #2]
    sub w11, w12, w11
    ccmp w8, #0, #4, ne
    cset w10, eq
    lsl w11, w11, w10

// In the second pass multiply by X, doubling interior columns for their
// conjugate partners in the real inverse transform.
    cmp w3, #784
    b.eq Lstore
    subs w8, w6, #784
    csel w8, w6, w8, lo
    ldrb w9, [x0, x8]
    mul w11, w11, w9
    udiv w9, w8, w4
    msub w8, w9, w4, w8
    sub w8, w8, #1
    cmp w8, #26
    cset w8, lo
    lsl w11, w11, w8
Lstore:
    str w11, [x2], #4
    add w6, w6, #1
    cmp w6, w3
    b.ne Ldiff
    udiv w5, w5, w4
    cbnz w5, Lspatial
    add x1, x1, x3, lsl #2
    cmp w3, #784
    mov w5, #784
    mov w7, #1
    mov w3, #1568
    b.eq Laxis

// Generate cos(k*2pi/756). The maximum phase index is 3600.
    mov x2, sp
    fmov d0, #1.0
    ldr d1, Lcos
    fadd d2, d1, d1
    mov w3, #1801
Ltable:
    stp d0, d1, [x2], #16
    fnmsub d0, d2, d1, d0
    fnmsub d1, d2, d0, d1
    subs w3, w3, #1
    b.ne Ltable

// Accumulate only the 57 real samples selected by .T[:, :3].flat[:57].
// w5..w8 are phase increments for A, B, row and column, respectively.
    mov w3, #-57
    mov w8, #0
Lx:
    mov w7, #0
Ly:
    mov w6, #0
Lchannel:
    mov w5, #0
Lfeature:
    fmov d0, xzr
    mov x9, x1
    mov w10, #0
La:
    mov w11, #0
Lb:
    mul w12, w10, w5
    madd w12, w11, w6, w12
    mov w13, w4
Lrow:
    mov w14, w12
    mov w15, w4
Lcol:
    ldr w16, [x9], #4
    ldr d1, [sp, x14, lsl #3]
    scvtf d2, w16
    fmadd d0, d1, d2, d0
    add w14, w14, w8
    subs w15, w15, #1
    b.ne Lcol
    add w12, w12, w7
    subs w13, w13, #1
    b.ne Lrow
    eor w11, w11, #1
    cbnz w11, Lb
    add w10, w10, #1
    cmp w10, #3
    b.ne La
    str d0, [x2], #8
    adds w3, w3, #1
    b.eq Lscores
    add w5, w5, #252
    cmp w5, #756
    b.lo Lfeature
    add w6, w6, #378
    cmp w6, #756
    b.lo Lchannel
    add w7, w7, #27
    cmp w7, #81
    b.lo Ly
    add w8, w8, #14
    b Lx

// Signed int64 powers. MUL naturally keeps the low 64 bits.
Lscores:
    mov x1, #0x7ff0000000000000
    fmov d2, x1
    adr x4, Lend
Lclass:
    fmov d0, xzr
    mov w5, #-57
Ldot:
    ldrb w6, [x4, w5, sxtw]
    mov x7, #1
    add w8, w3, #11
Lpower:
    mul x7, x7, x6
    subs w8, w8, #1
    b.ne Lpower
    scvtf d1, x7
    ldr d3, [x2, w5, sxtw #3]
    fmadd d0, d1, d3, d0
    adds w5, w5, #1
    b.ne Ldot
    fcmp d0, d2
    fcsel d2, d0, d2, mi
    csel w0, w3, w0, mi
    add w3, w3, #1
    cmp w3, #10
    b.ne Lclass
    add sp, sp, #16, lsl #12
    ret
Lcos:
    .quad 0x3fefffb792215c71
Lweights:
    .ascii "+0GZe1hI-YUmra./_J&UyWxx=xq3f+2_e|#p&fw&0 &SsG-R.b%]Ho@9P"
Lend:
