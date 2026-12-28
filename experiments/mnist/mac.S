// macOS arm64 entry point. Darwin read, write and exit system calls.
.text
    sub sp, sp, #784
Lframe:
    mov x3, #0
    mov x2, #784
Lstart:
    mov x4, sp
Lio:
    // Read or write the entire record. A syscall can return a second value
    // in x1, so preserve the current buffer pointer separately in x4.
    mov x0, x3
    mov x1, x4
    add x16, x3, #3         // stdin -> read (3), stdout -> write (4)
    svc #0x80
    b.cs Lerror
    cbz x0, Leof
    add x4, x4, x0
    subs x2, x2, x0
    b.ne Lio
    cbnz x3, Lframe

    mov x0, sp
    bl Ldigit
    mov w2, #0x0a30
    add w0, w2, w0
    strh w0, [sp]
    mov x3, #1
    mov x2, #2
    b Lstart

Leof:
    cmp x2, #784
    b.eq Lexit
Lerror:
    mov x0, #1
Lexit:
    mov x16, #1
    svc #0x80

#include "arm64.S"
