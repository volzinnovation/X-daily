# Linux x86-64. The .text section itself is the complete executable.
# One raw, row-major MNIST image on stdin, one ASCII digit on stdout.
.intel_syntax noprefix
.text
.equ base,0x400000
begin:
    .ascii "\177ELF\002\001\001"
    .byte 0
entry:
    # Fit the stack setup inside the eight ELF identification padding bytes.
    enter 32768,0
    push rsp
    pop rsi
    jmp rd
    .short 2,62                         # ET_EXEC, EM_X86_64
    .long 1
    .quad base+entry-begin
    .quad 56
coords:
    # Unused section metadata holds four triples. Each gives the divisor
    # for the input index, the divisor for the feature and a phase scale.
    # The last scale doubles as e_phentsize. Walk from column to axis A.
    .byte 3,1
    .short 1008
    .byte 2,3
    .short 1512
    .byte 28,6
    .short 108
    .byte 28,18
    .short 56
    .long 1,5                           # PT_LOAD, RX
    .quad 0,base
angle:
    .double 0.0020777729190408684        # 2*pi / 3024 in p_paddr
    .quad end-begin,end-begin
rd:
    # Linux clears the general registers used here on entry. The first
    # instructions also occupy p_align, unused for this fixed mapping.
    mov edx,784
    syscall
    cmp eax,edx
    je ok
    push 60
    pop rax
    syscall
ok:
    # Keep the byte image at rsp, then append X, d(X), d(d(X)) as int32.
    lea rdi,[rsi+rax]
    xchg eax,ecx
    xor eax,eax
copy:
    lodsb
    stosd
    loop copy
    mov bl,28
    push rbx
    pop rbp
grad:
    # ebx = stride, ebp = axis size, edx = number of input elements.
    push rdx
    xor ecx,ecx
g:
    mov eax,ecx
    cdq
    div ebx
    cdq
    div ebp
    push rcx
    lea eax,[rcx+rbx]
    test edx,edx
    jz diff
    sub ecx,ebx
    inc edx
    cmp edx,ebp
    jne diff
    pop rax
    push rax
diff:
    # Clamp both indices and double one-sided differences. Each pass
    # computes exactly twice the corresponding NumPy gradient.
    sete dl
    mov eax,[rsi+rax*4]
    sub eax,[rsi+rcx*4]
    mov cl,dl
    shl eax,cl
    pop rcx
    stosd
    inc ecx
    cmp ecx,[rsp]
    jne g
    pop rdx
    mov bpl,28
    imul ebx,ebx,37                    # strides 784 -> 28 -> 1 -> 0
    shr ebx,10
    jne grad
    lea rsi,[rsi+rdx*4]
    cmp dh,3                            # first pass had 784 elements
    jne finish
    mov ebx,edx
    mov bpl,2
    add edx,edx
    jmp grad
finish:
    lea rdi,[rsi-4]
    shr edx,1
    xchg ebx,edx
    imul ecx,ebx,6
weight:
    # Multiply each plane by X. Double the interior frequency columns
    # for their conjugate partners in the inverse real transform.
    lea eax,[rcx-1]
    cdq
    div ebx
    mov al,byte ptr [rsp+rdx]          # quotient is at most 5, so eax fits in al
    xchg eax,edx
    div bpl
    dec ah
    cmp ah,26
    jnc edge
    add edx,edx
edge:
    imul edx,[rdi+rcx*4]
    mov [rdi+rcx*4],edx
    loop weight
    add ebp,ebp                         # feature indices 56 down to 0
feature:
    fldz
    mov cx,4704
pixel:
    lea eax,[rcx-1]
    mov ebx,ebp
    mov esi,base+16
    push rcx
    cdq
phase:
    # Decode (A,B,row,col) and (x,y,b,a), adding integer multiples
    # of 2*pi/3024. Only the 57 selected real outputs are needed.
    div byte ptr [rsi+36]
    xchg eax,ebx
    div byte ptr [rsi+37]
    mov cl,ah
    mul bh
    imul ax,word ptr [rsi+38]
    add edx,eax
    movzx eax,bl
    movzx ebx,cl
    sub si,4                            # stop at the aligned load address
    jne phase
    push rdx
    fild dword ptr [rsp]
    pop rax
    pop rcx
    fmul qword ptr [rsi+80]            # angle at file offset 80
    fcos
    fimul dword ptr [rdi+rcx*4]
    faddp
    loop pixel
    push rax
    fstp qword ptr [rsp]
    dec ebp
    jns feature
    mov bl,11
    fld qword ptr [rsi+43]             # header bytes at 43 read as 2.3e212
digit:
    fldz
    mov cl,57
dot:
    # edx is zero after feature 0. All products wrap to 64 bits, then
    # FILD interprets the result as a signed integer.
    mov dl,byte ptr [rcx+woff]
    push rcx
    mov ecx,ebx
    push 1
    pop rax
power:
    imul rax,rdx
    loop power
    pop rcx
    push rax
    fild qword ptr [rsp]
    pop rax
    fmul qword ptr [rsp+rcx*8-8]
    faddp
    loop dot
    fcomi st(0),st(1)
    cmovb ebp,ebx                       # strict comparison keeps first tie
    fcmovnb st(0),st(1)
    fstp st(1)
    inc ebx
    cmp bl,21
    jne digit
    add ebp,37                          # exponent - 11 + ASCII '0'
    push rbp
    push rsp
    pop rsi
    mov dl,1
    mov edi,edx
    mov eax,edx
    syscall
    xor edi,edi
    push 60
    pop rax
    syscall
weights:
    .ascii "+0GZe1hI-YUmra./_J&UyWxx=xq3f+2_e|#p&fw&0 &SsG-R.b%]Ho@9P"
end:
.equ woff,base+weights-begin-1
