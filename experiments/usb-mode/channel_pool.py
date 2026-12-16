"""Exercise the RTOS channel pool and task resume in the manager emulator."""
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC as PC
from unicorn.arm_const import UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_LR as LR, UC_ARM_REG_SP as SP

ALLOC = 0xa046fecc
CALLBACKS = {6:0xa046c854, 7:0xa046c8d0, 8:0xa046c95c, 9:0xa046f4d8,
             10:0xa046c9e8, 26:0xa046e240}


def allocate(u, run, read, put, keys, channel, worker, registrations, config, end, case):
    transaction='_txn_' in case
    # The streaming buffers are supplied by the fixture. The input's two
    # optional buffer addresses remain null (branch A0470318).
    resume, registered = [], []
    def observe(cpu, pc, size, data):
        if pc == 0xa0470328:
            resume.append(cpu.reg_read(R0))
        else:
            registered.append((cpu.reg_read(R0),cpu.reg_read(R1)))
    for pc in (0xa0470328,0xa02c11b0):
        u.hook_add(UC_HOOK_CODE,observe,begin=pc,end=pc)

    event=26
    slot=0xa1456c7c+event*60
    u.mem_write(slot,bytes(60))
    put(slot,1)
    put(slot+4,0xa1740000+event*4)
    registrations[slot+8]=read(slot+4)
    # Teardown unregisters IDs 6-10 only. Preserve an existing ID 26.
    put(read(slot+4),0 if case.endswith('_empty26') else CALLBACKS[event])
    assert read(worker+0x30)==5 and read(worker+0x34)==1
    for index,key in enumerate(keys):
        obj=channel+index*0x150
        args=config+0x3000+index*0x100
        u.mem_write(args,bytes(0xc0))
        put(args,index)
        put(args+0x1c,1280 | 720<<16)
        put(args+0x20,1)
        put(args+0x24,config+0x1000+index*0x100)
        assert not read(key)
        busy=case.endswith('_busy'+str(index))
        missing=case.endswith(('_missing'+str(index),'_leak'+str(index)))
        if busy:
            u.mem_write(obj+8,b'\x01')
        if missing:
            put(args+0x24,0)
        before=bytes(u.mem_read(obj,0x150))
        sp=u.reg_read(SP)
        if transaction:
            continue
        u.reg_write(R0,args)
        u.reg_write(R1,key)
        u.reg_write(LR,end)
        run(ALLOC,end)
        assert u.reg_read(SP)==sp
        if busy or missing:
            assert u.reg_read(R0)==0xffffffff and not read(key)
            if '_leak' in case:
                assert read(obj+0x18)==1 and read(obj+0x1c)!=0
            else:
                assert read(obj+0x18)==read(obj+0x1c)==0
                assert u.mem_read(obj,0x150)==before
            assert len(resume)==index
            return False
        assert u.reg_read(R0)==0 and read(key)==read(obj)==obj
        assert read(obj+4)==0xa078a824 and u.mem_read(obj+8,2)==bytes([1,0])
        assert read(obj+0x18)==read(obj+0x1c)==0
        assert read(obj+0x64)==1 and read(read(obj+0x68))==0x100+index
        assert resume==[0x19] and read(worker+0x34)==0 and read(worker+0x30)==5
        assert registered==list(CALLBACKS.items())
        for event,cb in CALLBACKS.items():
            lock=0xa1456c84+60*event
            assert read(registrations[lock])==cb and read(lock+8)==0
    # An already initialized global pool with slot zero occupied. Let
    # the stock scanner choose among the remaining three objects.
    base=0xa19c6f44
    u.mem_write(base,bytes([1]))
    first=base+0x38
    for i in range(4):
        used=i==0 or case.endswith('_pipe_full')
        u.mem_write(first+i*0x88+4,bytes([int(used)]))
    slot=0xa1456c7c+19*60
    u.mem_write(slot,bytes(60))
    put(slot,1)
    put(slot+4,0xa1740000+19*4)
    registrations[slot+8]=read(slot+4)
    args=config+0x3400
    put(args,0)
    put(args+4,2)
    put(args+8,read(keys[0]))
    put(args+12,read(keys[1]))
    put(args+0x48,0xa021cc7c)
    assert read(0xa13c8224)==0
    if transaction:
        from pool_transaction import exercise
        if not exercise(u,run,read,put,keys,channel,worker,registrations,config,end,case,resume,registered):
            return False
    else:
        u.reg_write(R0,args)
        u.reg_write(R1,0xa13c8224)
        u.reg_write(LR,end)
        run(0xa045be3c,end)
    assert read(0xa19c6f50)==read(0xa19c6f54)==0
    if case.endswith('_pipe_full'):
        assert u.reg_read(R0)==0xffffffff and not read(0xa13c8224)
        assert all(u.mem_read(first+i*0x88+4,1)==bytes([1]) for i in range(4))
        return False
    pipe=read(0xa13c8224)
    assert u.reg_read(R0)==0 and pipe==first+0x88 and read(pipe)==pipe
    prefix=int(case.endswith('_txn_native'))
    if prefix:
        assert read(pipe+0x44)==read(0xa13c7d20)
    assert read(pipe+0x40)==2+prefix and read(pipe+0x84)==0xa021cc7c
    if not transaction:
        u.reg_write(R0,pipe)
        u.reg_write(LR,end)
        run(0xa045bf5c,end)
    assert u.reg_read(R0)==0 and u.reg_read(SP)==sp
    assert u.mem_read(pipe+4,4)==bytes([1,1,0,0])
    assert read(0xa19c6f50)==read(0xa19c6f54)==0
    for i,key in enumerate(keys):
        assert read(pipe+0x44+4*(i+prefix))==read(key) and read(read(key)+12)==pipe
    assert read(registrations[slot+8])==0xa046e6fc
    return True


def seed_waiter(u, put, worker, suspended):
    """Synthetic one-waiter queue and occupied priority list, CPU 0."""
    queue, peer, stack = 0xa19c9e80, 0xa1760000, 0xa1770000
    u.mem_write(queue,bytes(0x40))
    for offset,value in ((8,4),(12,1),(20,1),(40,worker),(44,1)):
        put(queue+offset,value)
    for offset,value in ((8,stack+0x100),(12,stack),(16,stack+0x3ff),
                         (0xc4,stack+0x100),(0x2c,8),(0x3c,8),
                         (0x70,queue),(0x80,stack+0x200),(0x88,0xffffffff)):
        put(worker+offset,value)
    if suspended:
        put(worker+0x34,1)  # negative control: suspend requested again
    for addr in (stack,stack+0x400,stack+0xfc):
        put(addr,0xefefefef)
    put(0xa1796344+8*4,peer)
    put(peer+0x20,peer)
    put(peer+0x24,peer)
    put(0xa17962f8,peer)
    put(peer+0x3c,8)
    put(0xa179630c,peer)
    put(0xa1796314,peer)
    put(0xa1796780,0)

    def cpu_id(cpu,pc,size,data):
        cpu.reg_write(R0,0)
        cpu.reg_write(PC,cpu.reg_read(LR))
    u.hook_add(UC_HOOK_CODE,cpu_id,begin=0xa03c0cec,end=0xa03c0cec)


def verify_delivery(u, read, worker, msg, suspended):
    peer=0xa1760000
    assert u.mem_read(0xa1770200,16)==msg
    assert read(worker+0x88)==read(0xa19c9e80+0x2c)==read(0xa1796780)==0
    assert read(worker+0x30)==(3 if suspended else 0)
    assert read(peer+0x20)==read(peer+0x24)==(peer if suspended else worker)
    if not suspended:
        assert read(worker+0x20)==read(worker+0x24)==peer
