"""REC retry hooks for stock channel/pipe configuration in A021D274."""
LOCKS=(0xa19c6f48,0xa19c9ed0,0xa19ca020,0xa19ca170)


def install_native(section):
    state=section.slot
    load=f'movw ip,#{state&65535}\nmovt ip,#{state>>16}\n'
    # Phase 6 exists only during the explicit retry after a completed teardown.
    section.redirect(26,0xa021da8c,load+"""
        blt 0xa021e12c
        ldr r3,[ip,#40]
        cmp r3,#6
        beq 0xa021e12c
        b 0xa021da90
    """)
    section.redirect(27,0xa021e130,load+"""
        ldr r3,[ip,#40]
        cmp r3,#6
        bne 0xa021da90
        ldr r3,[ip,#44]
        cmp r3,#4
        cmpeq r0,#0
        beq complete
        mvn r4,#0
        str r4,[ip,#40]
        b 0xa021e030
    complete:
        str r0,[ip,#40]
        str r0,[ip,#44]
        b 0xa021da90
    """)
    # Keep stock callers intact outside this retry. Entry via BL preserves
    # the exact native continuation, even on the ordinary tail-call path.
    for index,(site,target) in enumerate(((0xa021d6c8,0xa046fecc),
            (0xa021d778,0xa046fecc),(0xa021d85c,0xa045be3c),(0xa021d86c,0xa045bf5c))):
        source=load+f"""
            ldr r2,[ip,#40]
            cmp r2,#6
            bne 0x{target:x}
            mov r2,#{index}
        """
        if index:
            source+=f'b 0x{common:x}'
        else:
            source+="""
                push {r4-r10,lr}
                mov r4,r0
                mov r5,r1
                mov r6,ip
                movw r7,#0x8210
                movt r7,#0xa13c
                ldr r8,[r6,#48]
                ldr r9,[r6,#44]
                mvn r10,#0
                cmp r2,r9
                bne abort
                cmp r9,#1
                beq secondary
                cmp r9,#2
                beq create
                cmp r9,#3
                beq bind
                ldrb r0,[r4]
                cmp r0,#0
                bne abort
                ldr r0,[r7]
                ldr r1,[r7,#0xc8]
                orrs r0,r0,r1
                ldreq r0,[r7,#0x14]
                cmpeq r0,#0
                bne abort
            """
            for bit,lock in enumerate(LOCKS):
                source+=f"""
                    movw r0,#{lock&65535}
                    movt r0,#{lock>>16}
                    mov r1,#0
                    bl 0xa03bc46c
                    cmp r0,#0
                    bne abort
                    orr r8,r8,#{1<<bit}
                """
            source+="""
                movw r3,#0x9ec0
                movt r3,#0xa19c
                ldrh r0,[r3,#8]
                add r3,r3,#0x150
                ldrh r1,[r3,#8]
                orr r0,r0,r1
                add r3,r3,#0x150
                ldrh r1,[r3,#8]
                orrs r0,r0,r1
                bne abort
                movw r3,#0x9da8
                movt r3,#0xa19c
                ldr r0,[r3,#0x30]
                cmp r0,#5
                ldreq r0,[r3,#0x34]
                cmpeq r0,#1
                bne abort
                movw r3,#0x70f0
                movt r3,#0xa145
                ldrsh r2,[r3]
                cmp r2,#0
                ble abort
                ldr r3,[r3,#4]
                cmp r3,#0
                beq abort
                movw r1,#0xe6fc
                movt r1,#0xa046
                mov r0,#0
            scan:
                ldr ip,[r3],#4
                cmp ip,r1
                beq allocate
                cmp ip,#0
                moveq r0,#1
                subs r2,r2,#1
                bne scan
                cmp r0,#0
                beq abort
                orr r8,r8,#16
                b allocate
            secondary:
                ldrb r0,[r4]
                cmp r0,#1
                bne abort
            allocate:
                mov r0,r4
                mov r1,r5
                bl 0xa046fecc
                b result
            create:
                mov r0,r4
                mov r1,r5
                bl 0xa045be3c
                b result
            bind:
                mov r0,r4
                bl 0xa045bf5c
            result:
                cmp r0,#0
                bne abort
                add r9,r9,#1
                str r9,[r6,#44]
                str r8,[r6,#48]
                cmp r9,#4
                popne {r4-r10,pc}
                mov r10,#0
                b unlock
            abort:
                cmp r9,#3
                blo channels
                ldr r0,[r7,#0x14]
                bl 0xa045c19c
                cmp r0,#0
                bne unlock
                str r0,[r7,#0x14]
                tst r8,#16
                beq channels
                movw r3,#0x70f0
                movt r3,#0xa145
                ldrsh r2,[r3]
                ldr r3,[r3,#4]
                movw r1,#0xe6fc
                movt r1,#0xa046
            find_new:
                ldr r0,[r3],#4
                cmp r0,r1
                beq remove_new
                subs r2,r2,#1
                bgt find_new
                b channels
            remove_new:
                mov r0,#19
                bl 0xa02c1298
                cmp r0,#0
                bne unlock
            channels:
                cmp r9,#2
                blo main
                ldr r0,[r7]
                bl 0xa04704fc
                cmp r0,#0
                bne unlock
                str r0,[r7]
                bic r8,r8,#4
            main:
                cmp r9,#1
                blo unlock
                ldr r0,[r7,#0xc8]
                bl 0xa04704fc
                cmp r0,#0
                bne unlock
                str r0,[r7,#0xc8]
                bic r8,r8,#2
            unlock:
            """
            for bit in reversed(range(4)):
                lock=LOCKS[bit]
                source+=f"""
                    tst r8,#{1<<bit}
                    beq skip{bit}
                    movw r0,#{lock&65535}
                    movt r0,#{lock>>16}
                    bl 0xa03bc498
                    cmp r0,#0
                    mvnne r10,#0
                skip{bit}:
                """
            source+="""
                mov r0,#0
                str r0,[r6,#48]
                cmp r10,#0
                popeq {r4-r10,pc}
                pop {r4-r10,lr}
                mvn fp,#0
                b 0xa021d5c8
            """
        section.redirect(28+index,site,source,'bl')
        if not index:
            common=section.blocks[28][0]+24
    # Stock mode 0 overwrites the first bind failure on subsequent callbacks.
    section.redirect(32,0xa045bfd8,load+"""
        mov r6,r0
        ldr r3,[ip,#40]
        cmp r3,#6
        bne 0xa045bfdc
        cmp r6,#0
        bne 0xa045c064
        b 0xa045bfdc
    """)
