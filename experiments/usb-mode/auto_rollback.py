"""ARM experiment for a serialized REC-49 with two known channel objects."""
from stop_ack import LOAD


def install_rollback(redirect,native=False):
    # slot+40: 0 initial, 1 starting, 2 first accepted, 3 first ready,
    # 4 second rejected, 5 released. slot+36 blocks unsafe re-entry.
    redirect(21,0xa0129100,LOAD+"""
        cmp r0,#0
        bne fail
        mov r1,#1
        str r1,[ip,#40]
        bl 0xa021e1a0
        cmp r0,#0
        bne rollback
        movw ip,#0x1000
        movt ip,#0xa210
        str r0,[ip,#40]
        b 0xa0129104
    rollback:
        movw ip,#0x1000
        movt ip,#0xa210
        ldr r1,[ip,#40]
        cmp r1,#4
        bne fail
        movw r3,#0x8210
        movt r3,#0xa13c
        ldr r0,[r3,#0xc8]
        ldr r1,[ip,#12]
        cmp r0,r1
        bne fail
        ldr r2,[r3]
        add r1,r1,#0x150
        cmp r2,r1
        bne fail
        ldr r1,[r3,#0x14]
        cmp r1,#0
        beq fail
        ldr r1,[r1]
        cmp r1,#0
        beq fail
        ldr r3,[r1,#0x40]
        sub r3,r3,#2
        cmp r3,#3
        bhi fail
        add ip,r1,r3,lsl #2
        ldr ip,[ip,#0x44]
        cmp ip,r0
        bne fail
        add ip,r1,r3,lsl #2
        ldr ip,[ip,#0x48]
        cmp ip,r2
        bne fail
        cmp r3,#0
        beq stop_main
        push {r4-r8,lr}
        mov r4,r0
        add r5,r1,#0x44
        add r6,r5,r3,lsl #2
        movw r7,#0x7d20
        movt r7,#0xa13c
        ldr r8,[r7]
        cmp r8,#0
        beq reject_list
        ldr r0,[r5]
        cmp r0,r8
        beq mandatory
        ldr r2,[r7,#0x1b8]
        cmp r0,r2
        bne reject_list
        add r5,r5,#4
    mandatory:
        cmp r5,r6
        bhs reject_list
        ldr r0,[r5],#4
        cmp r0,r8
        bne reject_list
        cmp r5,r6
        beq validated
        ldr r0,[r5],#4
        ldr r2,[r7,#-0x14]
        cmp r0,r2
        cmpeq r5,r6
        bne reject_list
    validated:
        add r5,r1,#0x44
    next_input:
        ldr r0,[r5],#4
        cmp r0,#0
        beq reject_list
        ldr r2,[r0,#4]
        cmp r2,#0
        beq reject_list
        ldr r3,[r2,#8]
        cmp r3,#0
        beq advance
        ldr r3,[r2,#12]
        cmp r3,#0
        beq reject_list
        mov r1,#0xc0000000
        blx r3
        cmp r0,#0
        bne reject_list
    advance:
        cmp r5,r6
        blo next_input
        mov r0,r4
        pop {r4-r8,lr}
        b stop_main
    reject_list:
        pop {r4-r8,lr}
        b fail
    stop_main:
        mov r1,#0xc0000000
        bl 0xa046e48c
        cmp r0,#0
        bne fail
        bl 0xa021e658
        cmp r0,#0
        bne fail
        movw ip,#0x1000
        movt ip,#0xa210
        mov r1,#5
        str r1,[ip,#40]
        mvn r4,#0
        b 0xa0128560
    fail:
        movw ip,#0x1000
        movt ip,#0xa210
        mvn r4,#0
        str r4,[ip,#36]
        b 0xa0128560
    """)
    redirect(22,0xa046eadc,LOAD+"""
        ldr r1,[ip,#40]
        ldr r2,[ip,#12]
        cmp r1,#1
        bne second
        cmp r6,r2
        cmpeq r0,#0
        moveq r1,#2
        streq r1,[ip,#40]
        b done
    second:
        cmp r1,#3
        add r2,r2,#0x150
        cmpeq r6,r2
        cmpeq r0,#11
        moveq r1,#4
        streq r1,[ip,#40]
    done:
        cmp r0,#0
        b 0xa046eae0
    """)
    redirect(23,0xa045c2fc,LOAD+"""
        ldr r1,[ip,#40]
        cmp r1,#2
        ldreq r1,[r7]
        ldreq r3,[ip,#12]
        cmpeq r1,r3
        cmpeq r0,#0
        moveq r1,#3
        streq r1,[ip,#40]
        b 0xa045c30c
    """)
    # Only a new explicit REC call may initialize a released pipe.
    redirect(24,0xa01290f4,LOAD+"""
        ldr r1,[ip,#40]
        cmp r1,#5
        bne ordinary
        movw r3,#0x8210
        movt r3,#0xa13c
        ldr r0,[r3]
        ldr r1,[r3,#0x14]
        orrs r0,r0,r1
        ldr r1,[r3,#0xc8]
        orrs r0,r0,r1
        mvnne r4,#0
        bne 0xa0128560
        """+("mov r1,#6\nstr r1,[ip,#40]" if native else "str r0,[ip,#40]")+"""
        b 0xa01290fc
    ordinary:
        bl 0xa021e218
        b 0xa01290f8
    """)
