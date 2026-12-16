"""Unicorn-only coordinator for a serialized two-channel allocation.

r0, r1: primary and secondary settings. r2: pipe settings. The caller
provides initialized pools and callback tables, as in channel_pool.py.
"""
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0 as R0, UC_ARM_REG_PC as PC
from unicorn.arm_const import UC_ARM_REG_LR as LR, UC_ARM_REG_SP as SP

ENTRY = 0xa2103000
LOCKS = (0xa19c6f48,0xa19c9ed0,0xa19ca020,0xa19ca170)


def install(u,config):
    # r4-r6 inputs, r7 base of output pointers, r8 lock mask,
    # r9 main channel, r10 result. Take locks in pipe -> slot order.
    source = """
        push {r4-r10,lr}
        mov r4,r0
        mov r5,r1
        mov r6,r2
        movw r7,#0x8210
        movt r7,#0xa13c
        mov r8,#0
        movw r9,#0x9ec0
        movt r9,#0xa19c
        mvn r10,#0
    """
    for i,addr in enumerate(LOCKS):
        source += f"""
        movw r0,#{addr & 65535}
        movt r0,#{addr >> 16}
        mov r1,#0
        bl 0xa03bc46c
        cmp r0,#0
        bne unwind
        orr r8,r8,#{1<<i}
        """
    source += """
        ldr r0,[r7]
        ldr r1,[r7,#0x14]
        ldr r2,[r7,#0xc8]
        orr r0,r0,r1
        orrs r0,r0,r2
        bne unwind
        ldrb r0,[r4]
        cmp r0,#0
        ldrbeq r0,[r5]
        cmpeq r0,#1
        ldreq r0,[r6,#4]
        cmpeq r0,#2
        bne unwind
        ldrh r0,[r9,#8]
        add r3,r9,#0x150
        ldrh r1,[r3,#8]
        add r3,r3,#0x150
        ldrh r2,[r3,#8]
        orr r0,r0,r1
        orrs r0,r0,r2
        bne unwind
        movw r3,#0x9da8
        movt r3,#0xa19c
        ldr r0,[r3,#0x30]
        cmp r0,#5
        ldreq r0,[r3,#0x34]
        cmpeq r0,#1
        bne unwind
        movw r3,#0x70f0
        movt r3,#0xa145
        ldr r0,[r3]
        cmp r0,#1
        bne unwind
        ldr r0,[r3,#4]
        cmp r0,#0
        ldrne r0,[r0]
        cmp r0,#0
        bne unwind
        mov r0,r4
        add r1,r7,#0xc8
        bl 0xa046fecc
        cmp r0,#0
        bne unwind
        mov r0,r5
        mov r1,r7
        bl 0xa046fecc
        cmp r0,#0
        bne main_only
        ldr r0,[r7,#0xc8]
        ldr r1,[r7]
        str r0,[r6,#8]
        str r1,[r6,#12]
        mov r0,r6
        add r1,r7,#0x14
        bl 0xa045be3c
        cmp r0,#0
        bne both
        ldr r0,[r7,#0x14]
        bl 0xa045bf5c
        mov r10,r0
        cmp r0,#0
        beq unwind
        ldr r0,[r7,#0x14]
        bl 0xa045c19c
        cmp r0,#0
        bne unwind
        str r0,[r7,#0x14]
        mov r0,#19
        movw r1,#0xe6fc
        movt r1,#0xa046
        bl 0xa02c1298
        cmp r0,#0
        bne unwind
    both:
        ldr r0,[r7]
        bl 0xa04704fc
        cmp r0,#0
        bne unwind
        str r0,[r7]
        bic r8,r8,#4
    main_only:
        ldr r0,[r7,#0xc8]
        bl 0xa04704fc
        cmp r0,#0
        bne unwind
        str r0,[r7,#0xc8]
        bic r8,r8,#2
    unwind:
    """
    # Successful A04704FC releases its channel lock at A04705B4.
    for i in reversed(range(len(LOCKS))):
        addr=LOCKS[i]
        source += f"""
        tst r8,#{1<<i}
        beq skip{i}
        movw r0,#{addr & 65535}
        movt r0,#{addr >> 16}
        bl 0xa03bc498
        cmp r0,#0
        mvnne r10,#0
    skip{i}:
        """
    source += """
        mov r0,r10
        pop {r4-r10,pc}
    """
    blob=bytes(Ks(KS_ARCH_ARM,KS_MODE_ARM).asm(source,ENTRY)[0])
    assert len(blob)<=0x1000
    u.mem_map(ENTRY,0x1000)
    u.mem_write(ENTRY,blob)
    # Bridge the synthetic platform arguments to the real setup backend.
    # Installed only for the second setup in this single-session fixture.
    bridge=ENTRY+0x800
    ks=Ks(KS_ARCH_ARM,KS_MODE_ARM)
    instructions=f"""
        push {{r0-r4,lr}}
        movw r0,#{(config+0x3000) & 65535}
        movt r0,#{(config+0x3000) >> 16}
        add r1,r0,#0x100
        add r2,r0,#0x400
        bl 0x{ENTRY:x}
        cmp r0,#0
        pop {{r0-r4,lr}}
        mvnne r0,#0
        bxne lr
        push {{r4-r11,lr}}
        b 0xa04705dc
    """
    assert len(blob)<0x800
    u.mem_write(bridge,bytes(ks.asm(instructions,bridge)[0]))
    site=0xa04705d8
    assert u.mem_read(site,4)==bytes.fromhex('f04f2de9')
    u.mem_write(site,bytes(ks.asm(f'b 0x{bridge:x}',site)[0]))
    u.ctl_remove_cache(site,site+4)


def exercise(u,run,read,put,keys,channel,worker,registrations,config,end,case,resume,registered):
    from channel_pool import CALLBACKS
    import sys
    linked='--linked' in sys.argv
    if not linked:
        install(u,config)
    mode=case.split('_txn_')[1]
    calls=[]
    if mode in ('bind_error','bind_first','existing'):
        def fault(cpu,pc,size,data):
            calls.append(cpu.reg_read(R0))
            if len(calls)==(1 if mode=='bind_first' else 2):
                cpu.reg_write(R0,0xffffffff)
                cpu.reg_write(PC,pc+4)
        u.hook_add(UC_HOOK_CODE,fault,begin=0xa045bfd4,end=0xa045bfd4)
    if mode=='existing':
        put(registrations[0xa1456c84+60*19],0xa046e6fc)
    if mode=='busy2':
        u.mem_write(channel+0x2a8,bytes([1]))
    if mode.startswith('busy'):
        put(worker+0x34,0)
        for event,cb in CALLBACKS.items():
            put(registrations[0xa1456c84+60*event],cb)
    if mode=='running':
        put(worker+0x34,0)
    if mode.startswith('held'):
        lock=LOCKS[int(mode[-1])]
        put(lock+8,1)
        put(lock+12,worker)
    before_locks=[(read(a+8),read(a+12)) for a in LOCKS]
    before_slots=[bytes(u.mem_read(channel+i*0x150,0x150)) for i in range(3)]
    before_task=bytes(u.mem_read(worker,0xd4))
    before_events={ptr:read(ptr) for ptr in registrations.values()}
    sp=u.reg_read(SP)
    assert u.reg_read(LR)==0xa021dff4
    if linked:
        from rtos_link import STATE
        from unicorn.arm_const import (UC_ARM_REG_R1 as R1, UC_ARM_REG_R3 as R3,
                                      UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6)
        assert read(STATE+40)==6
        saved=u.context_save()
        visited=[]
        native_list=mode.startswith('native')
        aux=config+0x3800
        if native_list:
            put(0xa13c7d20,aux)
            put(aux,aux)
            put(aux+4,0xa078a7bc)
        def fixture(cpu,pc,size,data):
            visited.append(pc)
            if pc==0xa021d280:
                cpu.reg_write(R4,0xa13c82d8)
                cpu.reg_write(R5,cpu.reg_read(SP)+0xb0)
                cpu.reg_write(R6,0xa13c82b4)
                cpu.mem_write(0xa13c82bb,bytes([1]))
                cpu.reg_write(R0,config+0x3000)
                cpu.reg_write(R1,0xa13c82d8)
                cpu.reg_write(PC,0xa021d6c8)
            elif pc==0xa021d6f8:
                cpu.reg_write(R0,config+0x3100)
                cpu.reg_write(R1,0xa13c8210)
                cpu.reg_write(PC,0xa021d778)
            elif pc in (0xa0211934,0xa0210894,0xa020feec,0xa045ecd0,0xa045e448,0xa045dd8c):
                cpu.reg_write(R0,0)
                cpu.reg_write(PC,cpu.reg_read(LR))
            elif pc==0xa021d798:
                put(config+0x3408,read(0xa13c82d8))
                put(config+0x340c,read(0xa13c8210))
                cpu.reg_write(R0,config+0x3400)
                cpu.reg_write(R1,0xa13c8224)
                cpu.reg_write(PC,0xa021d85c)
            elif pc==0xa021da90:
                cpu.context_restore(saved)
                cpu.reg_write(PC,0xa021dff0)
            else:
                cpu.emu_stop()
        platform=(0xa0211934,0xa0210894,0xa020feec,0xa045ecd0,0xa045e448,0xa045dd8c) if native_list else (0xa021d798,)
        gates=[u.hook_add(UC_HOOK_CODE,fixture,begin=a,end=a) for a in
               (0xa021d280,0xa021d6f8,0xa021da90,0xa021dff4,0xa021e030)+platform]
        u.reg_write(R3,0)
        u.reg_write(R4,0)
        u.emu_start(0xa021da88,end,count=100000)
        for hook in gates:
            if not native_list or hook!=gates[-1]:
                u.hook_del(hook)
        assert visited[0]==0xa021d280 and read(STATE+48)==0
        if mode in ('ok','native'):
            assert u.reg_read(PC)==0xa021dff4 and read(STATE+40)==0
        else:
            assert u.reg_read(PC)==0xa021e030 and u.reg_read(R4)==0xffffffff
    else:
        gate=u.hook_add(UC_HOOK_CODE,lambda cpu,*args: cpu.emu_stop(),
                        begin=0xa021dff4,end=0xa021dff4)
        u.emu_start(0xa04705d8,end,count=100000)
        u.hook_del(gate)
        assert u.reg_read(PC)==0xa021dff4
    assert u.reg_read(SP)==sp
    assert [(read(a+8),read(a+12)) for a in LOCKS]==before_locks
    if mode in ('ok','native'):
        assert u.reg_read(R0)==0 and resume==[0x19]
        assert registered==list(CALLBACKS.items())+[(19,0xa046e6fc)]
        assert read(worker+0x34)==0
        return True
    assert u.reg_read(R0)==0xffffffff and not read(0xa13c8224)
    assert not any(read(key) for key in keys)
    assert before_events=={ptr:read(ptr) for ptr in registrations.values()}
    assert before_task==u.mem_read(worker,0xd4)
    if mode.startswith(('busy','held','running','missing0')):
        assert not resume and not registered
        for i,slot in enumerate(before_slots):
            assert u.mem_read(channel+i*0x150,0x150)==slot
    else:
        assert mode in ('missing1','pipe_full','bind_error','bind_first','existing')
        if mode in ('bind_error','bind_first','existing'):
            assert len(set(calls))==len(calls)==(1 if mode=='bind_first' else 2)
            assert u.mem_read(0xa19c6f44+0x38+0x88+4,4)==bytes.fromhex('000000ff')

        assert resume==[0x19] and registered==list(CALLBACKS.items())+([(19,0xa046e6fc)] if mode in ("bind_error","existing") else [])
        assert all(not read(channel+i*0x150+8) for i in (0,1))
    return False
