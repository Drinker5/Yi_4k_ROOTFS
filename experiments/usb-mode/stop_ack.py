"""ARM hooks shared by the emulator overlay and offline RTOS linker.

One serialized manager, one channel. The manager owns issued and quarantine.
The worker owns completed. A timeout leaves the channel quarantined even
if the worker finishes later. No stack pointer crosses the queue.
"""
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

CODE = 0xa2100000
SLOT = CODE + 0x1000
CHANNEL = 0xa19c9ec0
LOAD = 'movw ip, #0x1000\nmovt ip, #0xa210\n'


def install_pool_guard(redirect):
    # The null stream descriptor path originally skips the slot unlock.
    # Only redirect its conditional branch, preserving the error logger.
    redirect(25,0xa046ffd0,"""
        add r0,r4,#0x10
        bl 0xa03bc498
        b 0xa04703b8
    """,'beq')


def install(u, recovery=False, teardown=False, automatic=False, pool_guard=False, layout=None):
    asm = Ks(KS_ARCH_ARM, KS_MODE_ARM)
    if layout is None:
        u.mem_map(CODE, 0x3000)

    def redirect(index, at, source, op='b'):
        if layout is not None:
            layout.redirect(index,at,source,op)
            return
        target = CODE + index * 0x100 + (0x1000 if index>=16 else 0)
        assert target+0x100<=SLOT or target>=SLOT+0x1000
        if index==21:
            target=CODE+0x2a00
        body = bytes(asm.asm(source, target)[0])
        assert 0 < len(body) <= (0x600 if index==21 else 0x100) and abs(target-at) < 0x1fffffc
        u.mem_write(target, body)
        u.mem_write(at, bytes(asm.asm(f'{op} 0x{target:x}', at)[0]))

    u.mem_write((layout.slot if layout else SLOT)+12, CHANNEL.to_bytes(4,'little'))
    if automatic:
        from auto_rollback import install_rollback
        install_rollback(redirect,native=layout is not None and pool_guard)
    if pool_guard:
        install_pool_guard(redirect)
    # Only the synchronous rollback call for channel zero is tagged.
    pending = """
        beq issue
        ldr r3,[ip,#4]
        dmb ish
        cmp r6,r3
        bne rejected
        str r6,[sp,#0x14]
        mov r7,#0
        b 0xa046e4e4
    rejected:
        ldr r3,[ip,#16]
        cmp r6,r3
        bne refuse
    issue:
    """ if recovery else 'bne refuse'
    redirect(0,0xa046e4bc, LOAD + """
        cmp r4, #0xc0000000
        bne plain
        ldr r6, [r5]
        ldr r3, [ip,#12]
        cmp r6, r3
        bne plain
        ldr r6, [ip,#8]
        cmp r6, #0
    """ + pending + """
        ldr r6, [ip]
        adds r6, r6, #1
        beq refuse
        str r6, [ip]
        str r6, [ip,#8]
        dmb ish
        str r6, [sp,#0x14]
        mov r6, #0
        mov r3, #1
        b 0xa046e4c0
    plain:
        mov r6, #0
        mov r3, #1
        str r6, [sp,#0x14]
        b 0xa046e4c0
    refuse:
        mvn r7, #0
        b 0xa046e4d8
    """)
    # Reject old or duplicate tagged deliveries before touching the channel.
    redirect(1,0xa046f034, LOAD + """
        ldr sb, [sp,#0x1c]
        ldr r0, [sp,#0x24]
        cmp r0, #0
        beq accept
        ldr r1, [ip,#12]
        cmp sb, r1
        bne 0xa046ec44
        ldr r1, [ip,#8]
        cmp r0, r1
        bne 0xa046ec44
        ldr r1, [ip,#4]
        cmp r0, r1
        beq 0xa046ec44
    accept:
        b 0xa046f038
    """)
    # Only the successful path goes through the publisher. Failure takes
    # the existing unlock branch at F068 without acknowledging the stop.
    redirect(2,0xa046f064, """
        strb r3, [sb,#9]
        bl 0xa03bc498
        cmp r0,#0
        bne 0xa046ec44
        ldr r0,[sp,#0x24]
        cmp r0,#0
        beq 0xa046ec44
    """ + LOAD + """
        dmb ish
        str r0,[ip,#4]
        b 0xa046ec44
    """)
    # Called conditionally after successful mutex acquisition.
    redirect(3,0xa046e508, LOAD + """
        ldrb r5,[r6,#9]
        ldr r0,[sp,#0x14]
        cmp r0,#0
        beq done
        ldr r1,[ip,#4]
        dmb ish
        cmp r0,r1
        movne r5,#1
    done:
        mov r0,r4
        bl 0xa03bc498
        b 0xa046e514
    """,'beq')
    # Only the caller releases quarantine after the auxiliary check.
    redirect(4,0xa046e53c, LOAD + """
        mov r7,r0
        cmp r7,#0
        bne 0xa046e540
        ldr r1,[sp,#0x14]
        cmp r1,#0
        beq 0xa046e540
        ldr r2,[ip,#8]
        cmp r1,r2
        bne mismatch
        mov r2,#0
        dmb ish
        str r2,[ip,#8]
        b 0xa046e540
    mismatch:
        mvn r7,#0
        b 0xa046e540
    """)
    for i, (entry, push) in enumerate(((0xa046eaa4,'{r4,r5,r6,r7,lr}'),
                                       (0xa04704fc,'{r4,r5,r6,lr}'))):
        redirect(i+5, entry, LOAD + f"""
            ldr r2,[ip,#8]
            cmp r2,#0
            beq allow
            ldr r2,[r0]
            ldr r3,[ip,#12]
            cmp r2,r3
            mvneq r0,#0
            bxeq lr
        allow:
            push {push}
            b 0x{entry+4:x}
        """)
    if teardown:
        # Snapshot checks for a serialized caller. Neither check is a lock.
        redirect(12,0xa021e658,LOAD + """
            ldr r3,[ip,#36]
            cmp r3,#0
            bne reject
            ldr r3,[ip,#8]
            cmp r3,#0
            bne reject
            movw r1,#0x8210
            movt r1,#0xa13c
            ldr r0,[r1,#0x14]
            cmp r0,#0
            beq main
            ldr r0,[r0]
            cmp r0,#0
            beq reject
            ldrh r2,[r0,#6]
            cmp r2,#0
            bne reject
        main:
            ldr r0,[r1,#0xc8]
            cmp r0,#0
            beq second
            ldrb r2,[r0,#9]
            ldr r3,[r0,#0x18]
            orrs r2,r2,r3
            bne reject
        second:
            ldr r0,[r1]
            cmp r0,#0
            beq proceed
            ldrb r2,[r0,#9]
            ldr r3,[r0,#0x18]
            orrs r2,r2,r3
            bne reject
        proceed:
            movw r2,#0x457c
            b 0xa021e65c
        reject:
            mvn r0,#0
            bx lr
        """)
        # A04704FC normally ignores failed deregistration/suspend calls.
        for i,site in enumerate((0xa0470560,0xa0470570,0xa0470580,
                                 0xa0470590,0xa04705a0,0xa04705a8)):
            callee=0xa03bc318 if i==5 else 0xa02c1298
            redirect(13+i,site,f"""
                bl 0x{callee:x}
                cmp r0,#0
                beq 0x{site+4:x}
                mvn r0,#0
                pop {{r4,r5,r6,pc}}
            """)
        # Preserve the last helper's status and forbid setup on failure.
        redirect(19,0xa021e708,"b 0xa021e70c")
        # A partial teardown cannot be safely repeated as a fresh REC.
        redirect(20,0xa01290fc,LOAD + """
            cmp r0,#0
            strne r0,[ip,#36]
            mvnne r4,#0
            bne 0xa0128560
            bl 0xa021d998
            b 0xa0129100
        """)
    if not recovery:
        return
    # Only TX_QUEUE_FULL proves that this send was not accepted. Retain
    # quarantine but permit another explicit stop with a fresh ticket.
    redirect(7,0xa046e4c8, LOAD + """
        cmp r0,#11
        bne finish
        ldr r1,[sp,#0x14]
        cmp r1,#0
        strne r1,[ip,#16]
    finish:
        subs r7,r0,#0
        b 0xa046e4cc
    """)
    # REC-49 may resume only its own failed, single-channel stop. Do not
    # authorize a different pipe or a direct channel cleanup from here.
    redirect(8,0xa01290a8,LOAD + """
        ldr r3,[ip,#36]
        cmp r3,#0
        bne deny
        ldr r3,[ip,#8]
        cmp r3,#0
        beq allow
        ldr r2,[ip,#20]
        cmp r2,r3
        bne deny
        ldr r2,[ip,#4]
        dmb ish
        cmp r2,r3
        ldrne r2,[ip,#16]
        cmpne r2,r3
        bne deny
        movw r2,#0x8224
        movt r2,#0xa13c
        ldr r2,[r2]
        ldr r3,[ip,#24]
        cmp r2,r3
        bne deny
        ldr r2,[r2]
        ldr r3,[ip,#28]
        cmp r2,r3
        bne deny
        ldrb r3,[r2,#6]
        cmp r3,#1
        bne deny
        ldrb r3,[r2,#0x3c]
        cmp r3,#0
        bne deny
        ldr r3,[r2,#0x40]
        cmp r3,#1
        bne deny
        ldr r2,[r2,#0x44]
        ldr r3,[ip,#32]
        cmp r2,r3
        bne deny
        ldr r2,[r2]
        ldr r3,[ip,#12]
        cmp r2,r3
        bne deny
    allow:
        movw r3,#0x334c
        b 0xa01290ac
    deny:
        mvn r4,#0
        b 0xa0128560
    """)
    # Propagate the mode-0 method failure via the existing unlock epilogue.
    redirect(9,0xa045c3a8, """
        cmp r0,#0
        bne 0xa045c470
        ldr r3,[r4,#0x40]
        b 0xa045c3ac
    """)
    # The wrapper normally proceeds to other destructors after failure.
    # Reject an inactive pipe before its fatal stop assertion.
    redirect(10,0xa021e290, """
        cmp r0,#0
        beq fail
        ldr r3,[r0]
        cmp r3,#0
        beq fail
        ldrb r3,[r3,#6]
        cmp r3,#0
        beq fail
        bl 0xa045c32c
        cmp r0,#0
        beq 0xa021e294
    fail:
        mvn r5,#0
        b 0xa021e3cc
    """)
    redirect(11,0xa01290f8, LOAD + """
        ldr r3,[ip,#8]
        cmp r3,#0
        bne pending
        str r3,[ip,#20]
        cmp r0,#0
        mvnne r4,#0
        bne 0xa0128560
        bl 0xa021e658
        b 0xa01290fc
    pending:
        movw r2,#0x8224
        movt r2,#0xa13c
        ldr r2,[r2]
        cmp r2,#0
        beq fail
        str r2,[ip,#24]
        ldr r2,[r2]
        cmp r2,#0
        beq fail
        str r2,[ip,#28]
        ldr r1,[r2,#0x40]
        cmp r1,#1
        bne fail
        ldr r2,[r2,#0x44]
        cmp r2,#0
        beq fail
        str r2,[ip,#32]
        str r3,[ip,#20]
    fail:
        mvn r4,#0
        b 0xa0128560
    """)
