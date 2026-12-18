"""Offline REC-04 model. Run with the unmodified raw RTOS image as argv[1].
Real REC, start, callback, worker dispatch and mutex acquisition code.
Synthetic pipe, task scheduling and queue delivery. No device I/O.
"""
import hashlib
from pathlib import Path
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_FPEXC, UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
    UC_ARM_REG_R10 as SL, UC_ARM_REG_R2 as R2, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC, UC_ARM_REG_SP as SP)

if __name__ == '__main__':
    raw = Path(sys.argv[1]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
manager, worker = 0xa13a20ec, 0xa19c9da8
pipe, channel = 0xa1700000, 0xa19c9ec0
outer, inner = 0xa19c6f48, channel + 0x10
flags, end = 0xa069b3c8, 0xa2000100


def trial(case, fixed=False, nested=False, guarded=False, propagate=False, bounded=False, stop_patch=False, ack=False, recovery=False, image=None):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(0xa0100000, 0x2000000)
    u.mem_write(0xa0100000, raw if image is None else image)
    automatic=case.startswith('partial_free_auto')
    if ack:
        from stop_ack import install, SLOT
        options=dict(recovery=recovery or automatic, teardown=case.startswith(('rec_free','partial_free')) and '_base' not in case, automatic=automatic, pool_guard=automatic and '_leak' not in case)
        if '--linked' in sys.argv:
            from rtos_link import link, STATE as SLOT
            section=link(original,**options)
            u.mem_write(0xa0100000,bytes(section.data))
        else:
            install(u,**options)
    u.reg_write(UC_ARM_REG_FPEXC,1<<30)
    get, setreg = u.reg_read, u.reg_write

    def read(addr):
        return int.from_bytes(u.mem_read(addr, 4), 'little')

    def put(addr, value):
        u.mem_write(addr, struct.pack('<I', value))

    for addr, length in [(manager,0xd4),(worker,0xd8),(pipe,0x100),
                         (channel,0x140),(outer,0x38)]:
        u.mem_write(addr, bytes(length))
    for addr, value in [(0xa13c8224,pipe),(pipe,pipe),(pipe+4,0x100),
                        (pipe+0x40,1),(pipe+0x44,0xa13c82d8),(pipe+0x84,0xa021cc7c),
                        (0xa13c82d8,channel),(0xa13c82dc,0xa078a824),
                        (0xa06d47a8,0),(flags,0),(0xa0fb334c,0),(0xa069b3c4,4),(0xa1055cd4,0xa1600000),(0xa0fb3364,0xa01282e0)]:
        put(addr,value)
    u.mem_write(channel+8,b"\x01")  # allocated encoder slot
    u.mem_write(channel+0x150+8,b"\x01")
    app = []
    messages, callbacks, sleeps, returns = [], [], [], []
    current = manager
    loop = 0xa046eaf8 if bounded else 0xa046eb04
    attempts = []
    stopping = False
    stop_posts, stop_delays, hardware_status = [], [], []
    lifecycle=[]
    teardown=case.startswith(('rec_free','partial_free'))
    releasing=False
    released,unlocks,services=[],[],[]
    registrations={}
    keys=[0xa13c82d8]
    if teardown:
        put(worker,0x54485244)
        put(worker+0x30,5)
        for event,cb in enumerate((0xa046c854,0xa046c8d0,0xa046c95c,0xa046f4d8,0xa046c9e8),6):
            slot=0xa1456c7c+event*60
            u.mem_write(slot,bytes(60))
            put(slot,1)
            put(slot+4,0xa1740000+event*4)
            put(read(slot+4),cb)
            registrations[slot+8]=read(slot+4)
        if 'callback' in case:
            put(registrations[0xa1456c84+8*60],0x1234)
        if case in ('rec_free_suspend','rec_free_suspend_base'):
            put(worker,0)
        for addr in (0xa13c8210,0xa13c7d28,0xa13c7c40,0xa13c7d20,0xa13c7d0c,
                     0xa19ca388,0xa19ca38c):
            put(addr,0)
        if case.startswith('partial'):
            keys.append(0xa13c8210)
            u.mem_write(channel+0x150,bytes(0x140))
            put(keys[1],channel+0x150)
            put(keys[1]+4,0xa078a824)
            u.mem_write(channel+0x150+0x44,b'\x01')
        for i,key in enumerate(keys):
            # A046FFE8/EC initialize the method table and self pointer.
            put(read(key),read(key))
            put(read(key)+4,0xa078a824)
            u.mem_write(read(key)+8,b'\x01')
            put(read(key)+12,0x100+i)
        u.mem_write(pipe+4,b'\x01')

    def verify_release():
        assert read(0xa13c8224)==0 and all(read(k)==0 for k in keys)
        assert u.mem_read(pipe+4,4)==bytes.fromhex('000000ff')
        expected=[channel,channel+0x150] if automatic else keys
        assert released==expected and unlocks==[0x1e]*len(keys),(released,unlocks)
        assert services==[6,7,8,9,10,worker],services
        assert all(read(ptr)==0 and read(lock+8)==0 for lock,ptr in registrations.items())
        assert read(worker+0x34)==1
        for i in range(len(keys)):
            obj=channel+i*0x150
            assert u.mem_read(obj+8,2)==bytes(2)
            assert read(obj+12)==0x0deadeed
            assert read(obj+0x18)==read(obj+0x1c)==0
        assert read(outer+8)==0

    def hook(cpu, pc, size, data):
        nonlocal releasing,stopping
        a,b = get(R0),get(R1)
        result = 0
        if image is not None and pc in (0xa03bc46c,0xa03bc498) and (
            a in (0xa1800014,0xa1800048,0xa1810014) or
            (0xa3000000 <= a < 0xa3000000 + 36*248 and (a-0xa3000000)%248 in (20,72))):
            setreg(R0,0)  # synthetic FIFO slot, uncontended locks
            setreg(PC,get(LR))
            return
        if pc in (0xa021e218,0xa021e658,0xa021d998):
            lifecycle.append(pc)
            if automatic and pc==0xa021d998:
                return
            if teardown and pc==0xa021e658 and (recovery or releasing or (automatic and stop_posts)):
                stopping=False
                releasing=True
                return
            if recovery and pc==0xa021e218:
                return
        if pc==0xa021e23c:
            setreg(PC,0xa021e280)  # bypass platform queries only
            return
        if pc==0xa021e29c:
            lifecycle.append(pc)
            setreg(PC,0xa021e3cc)  # omit other subsystem cleanup
            return
        if pc == 0xa0199a14:
            result = 0xffffffff if case=='filtered' else 0
        elif pc == 0xa03bc56c:
            if a==0xa13a2200:
                assert get(LR)==0xa01e6108 and get(R2)==0
                u.mem_write(b,struct.pack('<4I',*app[0][0]))
            else:
                result=16
        elif pc == 0xa03bc46c:
            assert a in (outer,inner,0xa13a22f0,channel+0x160,channel+0x2b0,0xa19ca020) or a in registrations
            if 0xa2103000<=get(LR)<0xa2104000 or 0xa03d4900<=get(LR)<0xa03d4f80 or 0xa03d2800<=get(LR)<0xa03d3000:
                assert b==0
            elif get(LR) in (0xa0470284,0xa047048c,0xa04704ac):
                assert b==0xffffffff
            elif stopping and stop_patch and a==inner and current==manager:
                assert b==0
            elif automatic and a==inner+0x150:
                assert b==0
            elif bounded and a==inner and current==manager and not stopping:
                assert b==0
                attempts.append(read(inner+12))
            else:
                assert b==0xffffffff
            setreg(PC,0xa03be424)  # bypass validation, run actual acquisition
            return
        if pc == 0xa03c0d4c:
            result = current
        elif pc == 0xa03bc498:
            if releasing and get(LR)==0xa04705b8:
                assert a in (inner,inner+0x150)
            else:
                assert read(a+12)==current and read(a+8)>=1
            setreg(PC,0xa03be960)
            return
        elif pc == 0xa03bc598 and a==0xa13a2200:
            app.append((struct.unpack('<4I',u.mem_read(b,16)),get(R2)))
            if len(app)==2:
                callbacks.append((app[-1][0][0],read(outer+12),read(flags)))
        elif pc == 0xa03bc598 and (stopping or (automatic and read(b)==1)):
            stopping=True
            assert a==0xa19c9e80 and get(R2)==(0 if ack and '--linked' in sys.argv else 1000)
            msg=bytes(u.mem_read(b,16))
            assert struct.unpack('<4I',msg)==(1,channel,0xc0000000,read(SLOT) if ack else 0)
            stop_posts.append(msg)
            if case=='partial_free_auto_stop_full':
                result=11
            if case=='partial_stop_full':
                result=0xb
            if case in ('rec_full','rec_retry','rec_unknown','rec_rebound','rec_reject_twice') and len(stop_posts)==1:
                result=9 if case=='rec_unknown' else 0xb
            if case=='rec_reject_twice':
                result=0xb
        elif pc == 0xa03bc598:
            assert a==0xa19c9e80 and get(R2)==(0 if bounded else 0xffffffff)
            messages.append(bytes(u.mem_read(b,16)))
            if automatic and len(messages)==3:
                # Exercise the actual ThreadX transfer to the waiting task.
                setreg(PC,0xa03bf3d4)
                return
            if automatic and len(messages)==2 and not case.endswith(('_uncertain','_timeout','_normal')):
                if case.endswith('_rebound'):
                    put(0xa13c8210,channel+0x2a0)
                u.mem_write(a,bytes(0x40))
                put(a+0xc,1)
                put(a+0x10,1)
                setreg(PC,0xa03bf3d4)
                return
            if case=='full':
                u.mem_write(a,bytes(0x40))
                put(a+0xc,1)
                put(a+0x10,1)
                setreg(PC,0xa03bf3d4)
                return
            if case in ('send_error','async_error') or (case.startswith('partial') and len(messages)==2 and not case.endswith(('_timeout','_normal'))):
                result=9
        elif pc == 0xa03bc320 and stopping:
            if automatic and a==10:
                raise AssertionError('unexpected start while stopping')
            assert a==1
            stop_delays.append(a)
        elif pc == 0xa03bc320 and image is not None and get(LR)==0xa0124a64:
            pass  # modeled delay before REC starts the configured pipe
        elif pc == 0xa03bc320:
            assert a==10 and read(outer+12)==manager
            sleeps.append(a)
            if automatic and len(messages)==(2 if case.endswith('_normal') else 4) and not case.endswith('_no_progress'):
                assert struct.unpack('<4I',messages[-1])==(0,channel+0x150,0x80000000,0)
                u.mem_write(channel+0x150+9,b'\x02')
            if case=='fresh_ready' and len(sleeps)==501:
                assert u.mem_read(channel+9,1)==b'\x00'
                u.mem_write(channel+9,b'\x02')
            if case=='last_ready' and len(sleeps)==499:
                put(inner+8,0)
                put(inner+12,0)
                u.mem_write(channel+9,b'\x02')
            if case=='sample500' and len(sleeps)==499:
                u.mem_write(channel+9,b'\x02')
            if case=='late' and len(sleeps)==500:
                u.mem_write(channel+9,b'\x02')
        elif pc == 0xa045c2fc:
            returns.append(a)
            return
        elif pc == 0xa04f8dec:
            assert b==0 or (get(LR)==0xa046cf78 and b==255 and get(R2)==10)
            u.mem_write(a,bytes([b])*get(R2))
            result=a
            setreg(PC,get(LR) & ~1)
            setreg(R0,result)
            return
        setreg(R0,result)
        setreg(PC,get(LR))

    for pc in (0xa03bc56c,0xa03bc3f0,0xa019ca44,0xa0199a14,0xa021e218,0xa021e658,0xa021d998,0xa03bc46c,0xa03bc498,
               0xa02a70ec,0xa03bc6a0,0xa03bc41c,0xa030f5ac,0xa03c0d4c,0xa03c13b0,
               0xa03c1428,0xa03bc598,0xa03bc320,0xa045c2fc,0xa04f8dec):
        u.hook_add(UC_HOOK_CODE,hook,begin=pc,end=pc)

    def run(start,stop):
        try:
            u.emu_start(start,stop,count=50000)
        except Exception:
            print(hex(get(PC)),hex(get(LR)))
            raise
        assert get(PC)==stop,hex(get(PC))

    def complete_primary_start():
        # A modeled ready transition must also execute the ARM completion
        # that releases its queued-command reference, including late delivery
        # after the original sender has already timed out.
        if ack and '--linked' in sys.argv:
            saved=u.context_save()
            before=read(SLOT+52)
            assert 0 < before < 0x40000000
            run(0xa046f07c,0xa046ec44)
            assert read(SLOT+52)==before-1
            u.context_restore(saved)

    def ready_primary():
        u.mem_write(channel+9,b'\x02')
        complete_primary_start()

    def inject_stop_reference():
        # Artificial duplicate/stale deliveries bypass the real enqueue
        # hook. Model its command reservation, never a sender reservation.
        if ack and '--linked' in sys.argv:
            count=read(SLOT+52)
            assert count < 0x40000000
            put(SLOT+52,count+1)

    if recovery:
        for pc in (0xa021e23c,0xa021e29c):
            u.hook_add(UC_HOOK_CODE,hook,begin=pc,end=pc)
    if teardown:
        def capture(cpu,pc,size,data):
            if not releasing:
                return
            if pc==0xa021064c:
                if 'aux' in case:
                    setreg(R0,0xffffffff)
                    setreg(PC,get(LR))
                return
            if pc==0xa046ca74:
                released.append(get(R0))
            elif pc==0xa04705b8:
                unlocks.append(get(R0))
            else:
                if pc!=0xa04610b8:
                    services.append(get(R0))
                    return
                setreg(R0,0)
                setreg(PC,get(LR))
        for pc in (0xa046ca74,0xa04705b8,0xa04610b8,0xa02c1298,0xa03bc318,0xa021064c):
            u.hook_add(UC_HOOK_CODE,capture,begin=pc,end=pc)

    # Registration and task trampoline. Do not execute device initialization.
    setreg(SP,0xa2000000)
    for selector,entry in ((1,0xa01bd5a4),(0,0xa019d1e0)):
        put(0xa078b608,0xa1602000)
        put(0xa1602009,selector)
        setreg(LR,end)
        run(0xa02980c4,end)
        run(0xa01878fc,0xa0187900)
        assert get(SL)==selector
        run(0xa0187bc8,0xa0187be0)
        assert read(read(0xa13a236c))==entry
        run(0xa01e5bd4,entry)
    for reg,value in [(R0,0xe2001005),(R1,1280),(R2,720),(SP,0xa2000000),(LR,end)]:
        setreg(reg,value)
    run(0xa01e6598,end)
    assert app==[((0xe2001005,1280,720,0),0xffffffff)]
    # Synthetic active REC slot, no delayed event. Filter outcome is modeled.
    put(0xa104e594,0)
    put(0xa104e5a0,0xa1601000)
    put(0xa1601000,0xa069b3b0)
    put(0xa13a2370,0)
    put(get(SP)+0x2c,0xe8030001)
    put(get(SP)+0x30,0xe8030002)
    if case=='filtered':
        run(0xa019da24,0xa019dd84)
        assert not messages and not callbacks and read(outer+12)==0
        print('PASS negative filter skips REC dispatch')
        return
    if image is not None:
        dispatch_context = u.context_save()
    run(0xa019da24,0xa0113808)
    assert get(LR)==0xa019f8e0
    assert (get(R0),get(R1),get(R2))==app[0][0][:3]
    if recovery:
        stopping=True
        put(0xa19c71a8,0)
        put(pipe+0x84,0)
        if case!='rec_inactive':
            u.mem_write(pipe+6,b'\x01\x01')
        if case=='rec_pending':
            put(SLOT,1)
            put(SLOT+8,1)
            u.mem_write(0xa160000b,b'\x7f')
        saved_dispatch=u.context_save()
        def direct_stop():
            setreg(R0,0xa13c82d8)
            setreg(R1,0xc0000000)
            setreg(LR,end)
            run(0xa046e48c,end)
        def deliver(index):
            nonlocal current
            saved=u.context_save()
            current=worker
            setreg(SP,0xa1fe0000)
            u.mem_write(get(SP)+0x18,stop_posts[index])
            run(0xa046ec5c,0xa046ec44)
            current=manager
            u.context_restore(saved)

        def liveview(cpu,pc,size,data):
            assert current==worker and read(inner+12)==worker
            assert get(R0)==0 and get(R1)==0
            hardware_status.append(0xffffffff if case=='rec_dsp_error' else 0)
            setreg(R0,hardware_status[-1])
            setreg(PC,get(LR))
        u.hook_add(UC_HOOK_CODE,liveview,begin=0xa02c598c,end=0xa02c598c)
        if case in ('rec_success','rec_dsp_error') or teardown:
            u.mem_write(channel+9,b'\x02')
            run(0xa0113808,0xa046e4f0)
            deliver(0)
            if case=='rec_dsp_error':
                run(0xa046e4f0,0xa019db34)
                assert hardware_status==[0xffffffff] and read(SLOT+4)==0
                assert get(R0)==0xffffffff and lifecycle==[0xa021e218]
                assert read(outer+8)==read(inner+8)==0 and read(SLOT+8)==1
                assert u.mem_read(channel+9,1)==b'\x02'
                print('PASS DSP error prevented REC deinit')
                return
            if teardown and any(x in case for x in ('callback','suspend','aux')):
                baseline='_base' in case
                run(0xa046e4f0,0xa021d998 if baseline else 0xa019db34)
                assert read(outer+8)==0 and read(0xa13c8224)==0
                if 'callback' in case:
                    assert read(registrations[0xa1456c84+8*60])==0x1234
                if not baseline:
                    assert get(R0)==0xffffffff and 0xa021d998 not in lifecycle
                    assert read(keys[0])==(0 if 'aux' in case else channel)
                    assert read(SLOT+36)!=0
                    prior=(lifecycle.copy(),services.copy(),released.copy())
                    u.context_restore(saved_dispatch)
                    run(0xa0113808,0xa019db34)
                    assert get(R0)==0xffffffff and (lifecycle,services,released)==prior
                    assert len(stop_posts)==1 and not messages
                print('PASS',case,'setup reached' if baseline else 'setup blocked')
                return
            run(0xa046e4f0,0xa021d998)
            assert hardware_status==[0]
            assert lifecycle==[0xa021e218,0xa021e29c,0xa021e658]
            assert read(SLOT+8)==0 and read(outer+8)==0
            if teardown:
                verify_release()
                print('PASS REC deinit released pipe and channel')
                return
            assert u.mem_read(pipe+6,2)==bytes(2)
            print('PASS confirmed stop reached deinit')
            return
        run(0xa0113808,0xa019db34)
        assert get(R0)==0xffffffff and not callbacks and not messages
        assert read(outer+8)==0 and read(flags)==0
        assert lifecycle==([] if case=='rec_pending' else [0xa021e218])
        if case=='rec_pending':
            assert u.mem_read(0xa160000b,1)==b'\x7f' and not stop_posts
        elif case=='rec_inactive':
            assert not stop_posts
        else:
            assert len(stop_posts)==1 and read(SLOT+8)==1
            assert u.mem_read(pipe+6,2)==b'\x01\x01'
            assert read(SLOT+20)==1
            if case=='rec_rebound':
                put(pipe+0x44,pipe+0x200)
                put(pipe+0x200,channel)
            if case not in ('rec_retry','rec_full','rec_reject_twice'):
                u.context_restore(saved_dispatch)
                run(0xa0113808,0xa019db34)
                assert lifecycle==[0xa021e218] and len(stop_posts)==1
                assert get(R0)==0xffffffff
        if case=='rec_retry':
            assert read(SLOT+16)==1
            u.context_restore(saved_dispatch)
            run(0xa0113808,0xa046e4f0)
            assert read(SLOT)==2 and len(stop_posts)==2
            deliver(1)
            run(0xa046e4f0,0xa021d998)
            assert read(SLOT+4)==2 and read(SLOT+8)==0 and read(SLOT+20)==0
            assert lifecycle==[0xa021e218,0xa021e218,0xa021e29c,0xa021e658]
        if case=='rec_reject_twice':
            u.context_restore(saved_dispatch)
            run(0xa0113808,0xa019db34)
            assert read(SLOT+8)==read(SLOT+16)==read(SLOT+20)==2
            assert len(stop_posts)==2 and lifecycle==[0xa021e218]*2
        if case in ('rec_timeout','rec_unknown','rec_late','rec_changed'):
            assert read(SLOT+16)==0
            direct_stop()
            assert get(R0)==0xffffffff and len(stop_posts)==1
            if case in ('rec_late','rec_changed'):
                deliver(0)
                assert read(SLOT+4)==1 and read(SLOT+8)==1
                if case=='rec_changed':
                    u.mem_write(channel+9,b'\x02')
                u.context_restore(saved_dispatch)
                run(0xa0113808,0xa021d998 if case=='rec_late' else 0xa019db34)
                assert len(stop_posts)==1
                assert lifecycle==[0xa021e218]*2+([0xa021e29c,0xa021e658] if case=='rec_late' else [])
                assert read(SLOT+8)==int(case=='rec_changed')
        assert read(outer+8)==0 and read(inner+8)==0
        print('PASS',case,'REC recovery')
        return
    if bounded and case in ('full','send_error'):
        run(0xa0113808,0xa019db34)
        assert returns==[0xffffffff] and not attempts and not sleeps
        assert not callbacks and read(flags)==0 and read(outer+8)==0 and read(outer+12)==0
        if case=='full':
            assert read(0xa19c9e90)==1 and read(manager+0x30)!=5
        print('PASS',case,'rejected before polling')
        return
    if bounded and case in ('async_ok','async_error'):
        setreg(R0,0xa13c82d8)
        setreg(R1,1)
        setreg(LR,end)
        saved_sp=get(SP)
        run(0xa046eaa4,end)
        assert get(SP)==saved_sp and not attempts and not sleeps
        assert messages==[struct.pack('<4I',0,channel,1,0)]
        assert get(R0)==(0 if case=='async_ok' else 0xffffffff)
        print('PASS',case,'no polling')
        return
    if case=='full':
        run(0xa0113808,0xa03bf5c0)
        assert read(manager+0x30)==5 and read(manager+0x70)==0xa19c9e80
        assert read(outer+12)==manager and read(0xa19c9e90)==1
        assert not sleeps and not callbacks and read(flags)==0
        print('PASS full queue blocks before polling, depth 1')
        return
    if case=='recursive' or nested:
        put(outer+8,1)
        put(outer+12,manager)
    if case in ('null_handle','invalid_pipe','unsupported_mode'):
        if case=='null_handle':
            put(0xa13c8224,0)
        elif case=='invalid_pipe':
            put(pipe+4,0)
        else:
            put(pipe+0x3c,2)
        run(0xa0113808,0xa045c200)
        resume, saved_sp = get(LR), get(SP)
        run(0xa045c200,resume)
        assert get(R0)==0xffffffff and get(SP)==saved_sp
        run(resume,0xa019db34)
        leaked = not fixed and case!='unsupported_mode'
        count = int(nested) + int(leaked)
        assert read(outer+12)==(manager if count else 0)
        assert read(outer+8)==count
        assert not messages and not callbacks and read(flags)==(0 if guarded else 0x100000)
        print('PASS',case,'nested',nested,'outer count',count,'REC flags',hex(read(flags)))
        return
    def check_failed_stop():
        # Enter the real stop wrapper at its handle load, preserving the
        # exact failed start RAM. Halt before the fatal handler executes.
        assert u.mem_read(pipe+6,2)==bytes(2)
        before=list(messages)
        original=u.context_save()
        run(0xa021e280,0xa045c410)
        assert get(R1)==0xa0620a70 and get(R2)==0x141
        assert messages==before and read(outer+8)==0
        assert bytes(u.mem_read(0xa045c418,4))==bytes.fromhex('feffffea')
        u.context_restore(original)
        print('Observed',case,'stock stop reaches fatal path before posting')

    def channel_stop(dsp_error=False):
        # Offline scheduling only. The caller has seen state 2 and selected
        # the accepted first channel. Do not mark the entire pipe started.
        nonlocal current, stopping
        assert u.mem_read(channel+9,1)==b'\x02'
        assert read(outer+8)==0 and read(inner+8)==0
        stopping=True
        def dsp(cpu,pc,size,data):
            assert current==worker and read(inner+12)==worker
            assert get(R0)==0 and get(R1)==0
            hardware_status.append(0xffffffff if dsp_error else 0)
            setreg(R0,hardware_status[-1])
            setreg(PC,get(LR))
        u.hook_add(UC_HOOK_CODE,dsp,begin=0xa02c598c,end=0xa02c598c)
        put(0xa19c71a8,0)  # auxiliary service absent
        desc=0xa1710000
        stream=desc+0x200
        u.mem_write(desc,bytes(0x400))
        put(channel+0x64,1)
        put(channel+0x68,desc)
        put(desc+4,desc+0x100)
        put(desc+0x100,stream)
        u.mem_write(stream+5,b'\x01')
        service=[]
        def stream_service(cpu,pc,size,data):
            if releasing:
                return
            assert current==worker and get(R0)==stream+0x78
            assert u.mem_read(stream+5,1)==b'\x00'
            service.append(get(R0))
            setreg(R0,0)
            setreg(PC,get(LR))
        u.hook_add(UC_HOOK_CODE,stream_service,begin=0xa03bc318,end=0xa03bc318)
        assert read(0xa078a824+12)==0xa046e48c
        setreg(R0,0xa13c82d8)
        setreg(R1,0xc0000000)
        setreg(LR,end)
        saved_sp=get(SP)
        if case=='partial_stop_full':
            run(0xa046e48c,end)
            assert get(R0)==0xb and not stop_delays and not hardware_status
            assert u.mem_read(channel+9,1)==b'\x02'
            if ack:
                assert read(SLOT+8)==1 and read(SLOT+4)==0
            return
        run(0xa046e48c,0xa046e4f0)
        assert len(stop_posts)==1
        if case=='partial_stop_busy':
            put(inner+8,1)
            put(inner+12,worker)
            run(0xa046e4f0,end)
            assert get(R0)==0xffffffff and len(stop_delays)==500
            assert read(inner+12)==worker and read(inner+8)==1
            if ack:
                assert read(SLOT+8)==1 and read(SLOT+4)==0
            return
        delayed = case=='partial_last_poll'
        if delayed:
            # Resume the same ARM loop after 499 unsuccessful samples.
            def pause(cpu,pc,size,data):
                if len(stop_delays)==499:
                    cpu.emu_stop()
            hook_id=u.hook_add(UC_HOOK_CODE,pause,begin=0xa046e4f4,end=0xa046e4f4)
            u.emu_start(0xa046e4f0,end,count=100000)
            u.hook_del(hook_id)
            assert get(PC)==0xa046e4f4
            assert len(stop_delays)==499 and read(SLOT+4)==0
        saved=u.context_save()
        current=worker
        setreg(SP,0xa1fe0000)
        u.mem_write(get(SP)+0x18,stop_posts[0])
        failed=stop_patch and dsp_error
        edge=0xa046e544 if failed else 0xa046f064
        run(0xa046ec5c,edge)
        assert read(inner+12)==worker and u.mem_read(channel+9,1)==b'\x02'
        run(edge,0xa046ec44)
        assert read(inner+8)==0 and u.mem_read(channel+9,1)==bytes([2 if failed else 0])
        if ack:
            assert read(SLOT+4)==(0 if failed else 1) and read(SLOT+8)==1
        if case=='partial_duplicate':
            inject_stop_reference()
            run(0xa046ec5c,0xa046ec44)
            assert len(hardware_status)==len(service)==1 and read(SLOT+4)==1
        current=manager
        u.context_restore(saved)
        run(0xa046e4f4 if delayed else 0xa046e4f0,end)
        assert get(SP)==saved_sp and get(R0)==(0xffffffff if failed else 0)
        assert stop_delays==[1]*(500 if failed or delayed else 1)
        assert hardware_status==[0xffffffff if dsp_error else 0]
        assert service==([] if dsp_error else [stream+0x78])
        assert u.mem_read(stream+5,1)==bytes([int(dsp_error)])
        assert read(inner+8)==read(outer+8)==0 and read(flags)==0
        if ack:
            assert read(SLOT+8)==int(failed)
        stopping=False
        print('Observed channel stop',hex(get(R0)),'hardware stub',hex(hardware_status[0]))
        if case=='partial_second_ticket':
            stopping=True
            setreg(R0,0xa13c82d8)
            setreg(R1,0xc0000000)
            setreg(LR,end)
            run(0xa046e48c,0xa046e4f0)
            assert read(SLOT)==2 and read(SLOT+4)==1 and read(SLOT+8)==2
            saved=u.context_save()
            current=worker
            setreg(SP,0xa1fe0000)
            for index in (0,1):
                if index==0:
                    inject_stop_reference()  # replay of already consumed stop
                u.mem_write(get(SP)+0x18,stop_posts[index])
                run(0xa046ec5c,0xa046ec44)
                assert len(hardware_status)==index+1 and read(SLOT+4)==index+1
            current=manager
            u.context_restore(saved)
            run(0xa046e4f0,end)
            assert get(R0)==0 and read(SLOT+8)==0 and read(inner+8)==0
            stopping=False

    if case.startswith('partial'):
        put(pipe+0x40,2)
        put(pipe+0x48,keys[1] if teardown else pipe+0x200)
        put(pipe+0x200,channel+0x150)
        put(pipe+0x204,0xa078a824)
    if automatic:
        from unicorn.arm_const import UC_ARM_REG_R3
        initial=u.context_save()
        put(pipe+0x44,channel)
        put(pipe+0x48,channel+0x150)
        put(0xa19c71a8,0)
        config=0xa1750000
        u.mem_write(config,bytes(0x4000))
        put(config,config+0x100)
        put(config+0x100,config+0x200)
        put(0xa1a30f20,config+0x700)
        put(config+0x700+0x1c,config+0x900)
        for i in range(2):
            output=config+0x800+i*0x2c
            put(output,keys[i])
            put(output+0x18,(720 << 16) | 1280)
            put(output+0x1c,1)
            put(output+0x20,config+0x1000+i*0x100)
            put(config+0x1000+i*0x100,0x100+i)
            put(config+0x1004+i*0x100,config+0x100)
            put(channel+0x150*i+0x68,config+0x2000+i*0x100)
        put(config+0x278,0x54485244)
        put(config+0x2a8,5)
        def backend(cpu,pc,size,data):
            if pc==config+0x900:
                put(get(R2)+0x60,1000)
                put(get(R2)+0x64,30)
            if pc==0xa029c680:
                assert get(R2) in (0,0x64,0x74)
                if get(R2):
                    u.mem_write(get(R0),bytes(u.mem_read(get(R1),get(R2))))
            setreg(R0,0)
            setreg(PC,get(LR))
        for pc in (0xa0471b0c,0xa02cb738,0xa029c680,config+0x900):
            u.hook_add(UC_HOOK_CODE,backend,begin=pc,end=pc)
        def platform(cpu,pc,size,data):
            if pc==0xa021d9a4:
                # Execute the setup stack frame and actual return path.
                # Substitute the input configuration only.
                setreg(R0,1)
                setreg(R1,config)
                setreg(R2,2)
                setreg(UC_ARM_REG_R3,config+0x800)
                setreg(PC,0xa021dff0)
                return
            assert current==worker and read(inner+12)==worker
            hardware_status.append(0xffffffff if case.endswith('_dsp') else 0)
            setreg(R0,hardware_status[-1])
            setreg(PC,get(LR))
        for pc in (0xa021d9a4,0xa02c598c):
            u.hook_add(UC_HOOK_CODE,platform,begin=pc,end=pc)

        def enter_setup():
            gate=u.hook_add(UC_HOOK_CODE,lambda cpu,*args: cpu.emu_stop(),
                            begin=0xa04705d8,end=0xa04705d8)
            u.emu_start(0xa0113808,end,count=50000)
            u.hook_del(gate)
            assert get(PC)==0xa04705d8
            assert get(LR)==0xa021dff4
        def finish_setup(fail=False):
            gate=u.hook_add(UC_HOOK_CODE,lambda cpu,*args: cpu.emu_stop(),
                            begin=0xa021dff4,end=0xa021dff4)
            u.emu_start(0xa04705d8,end,count=50000)
            u.hook_del(gate)
            assert get(PC)==0xa021dff4
            assert get(R0)==(0xffffffff if fail else 0)
            if not fail:
                for i in range(2):
                    obj=channel+0x150*i
                    assert read(obj+0x60)==(720 << 16) | 1280
                    assert read(obj+0x64)==1 and read(read(obj+0x68))==0x100+i
        enter_setup()
        finish_setup()
        run(0xa021dff4,loop)
        assert read(SLOT+40)==2
        ready_primary()
        dispatch=0xa019db34
        if case.endswith('_normal'):
            run(loop,dispatch)
            assert returns==[0,0] and len(messages)==2 and not stop_posts and not released
            assert callbacks==[(0x10010001,manager,0)] and read(flags)==0x100000
            assert read(outer+8)==read(SLOT+40)==read(SLOT+36)==0
            print('PASS normal two-channel start without rollback')
            return
        if case.endswith(('_uncertain','_stop_full','_timeout','_rebound')):
            run(loop,dispatch)
            assert len(stop_posts)==int(case.endswith('_stop_full'))
            assert get(R0)==0xffffffff and read(SLOT+36)!=0 and not released
            assert read(outer+8)==0 and not callbacks and read(flags)==0
            if case.endswith('_timeout'):
                assert len(sleeps)==501 and len(messages)==2
                u.mem_write(channel+0x150+9,b'\x02')
                u.context_restore(initial)
                run(0xa0113808,dispatch)
                assert len(messages)==2 and not released and not stop_posts
            print('PASS',case,'retained resources')
            return
        run(loop,0xa046e4f0)
        assert read(SLOT+40)==4 and read(outer+8)==0 and len(stop_posts)==1
        assert returns==[0,0xffffffff] and len(messages)==2
        assert not callbacks and not released
        saved=u.context_save()
        current=worker
        setreg(SP,0xa1fe0000)
        u.mem_write(get(SP)+0x18,stop_posts[0])
        run(0xa046ec5c,0xa046ec44)
        current=manager
        u.context_restore(saved)
        run(0xa046e4f0,dispatch)
        assert get(R0)==0xffffffff and not callbacks and read(flags)==0
        if case.endswith(('_dsp','_callback')):
            assert read(SLOT+36)!=0
            if case.endswith('_dsp'):
                assert not released and read(SLOT+8)==1 and hardware_status==[0xffffffff]
            else:
                assert released==[channel,channel+0x150] and read(keys[0])==channel
            previous=lifecycle.copy()
            u.context_restore(initial)
            run(0xa0113808,dispatch)
            assert previous==lifecycle and len(messages)==2 and len(stop_posts)==1
            print('PASS',case,'re-entry blocked')
            return
        verify_release()
        assert read(SLOT+40)==5 and read(SLOT+36)==0 and hardware_status==[0]
        assert lifecycle==[0xa021e218,0xa021e658,0xa021d998,0xa021e658]
        releasing=False
        u.context_restore(initial)
        enter_setup()
        assert lifecycle[4:]==[0xa021d998]
        if case.endswith('_setup'):
            u.mem_write(channel+9,b'\x01')
            finish_setup(fail=True)
            run(0xa021dff4,dispatch)
            assert get(R0)==0xffffffff and read(SLOT+36)!=0 and len(messages)==2
            assert not callbacks and read(flags)==0
            print('PASS setup error prevented start after rollback')
            return
        from channel_pool import allocate, seed_waiter, verify_delivery
        saved=u.context_save()
        if '_txn_' in case:
            releasing=True
            services.clear()
            unlocks.clear()
        allocated=allocate(u,run,read,put,keys,channel,worker,registrations,config,end,case)
        releasing=False
        if not allocated:
            assert len(messages)==2 and not callbacks and read(flags)==0
            assert read(0xa13c8224)==0
            if '_txn_' in case:
                count=2 if case.endswith(('_pipe_full','_bind_error','_bind_first','_existing')) else int(case.endswith('_missing1'))
                assert unlocks==[0]*count and services==([19] if case.endswith("_bind_error") else [])+([6,7,8,9,10,worker] if count else [])
                run(get(PC),dispatch)
                assert get(R0)==0xffffffff and read(SLOT+36)!=0 and len(messages)==2
                assert not callbacks and read(flags)==0
                print('PASS',case,'ARM refused allocation, released',count)
                return
            if '_leak' in case:
                print('PASS',case,'reproduced stock lock leak')
                return
            # The harness chooses rollback here: the platform object builder
            # has not yet been connected to REC. Only published keys may go.
            owned=[read(key) for key in keys if read(key)]
            assert len(owned)==(2 if case.endswith('_pipe_full') else int(case.endswith('1')))
            occupied=channel+0x150*int(case.endswith('1'))
            previous=bytes(u.mem_read(occupied,0x150))
            if owned:
                releasing=True
                unlocks.clear()
                services.clear()
                setreg(LR,end)
                run(0xa021e658,end)
                assert get(R0)==0 and not any(read(key) for key in keys)
                assert all(u.mem_read(obj+8,1)==bytes(1) for obj in owned)
                assert services==[6,7,8,9,10,worker] and read(worker+0x34)==1
                assert all(not read(registrations[0xa1456c84+60*i]) for i in range(6,11))
                assert read(registrations[0xa1456c84+60*26])==0xa046e240
            if '_busy' in case:
                assert u.mem_read(occupied,0x150)==previous
            assert all(read(obj+0x18)==0 for obj in (channel,channel+0x150))
            print('PASS',case,'allocation refused, released',len(owned),'owned channels')
            return
        if '_txn_' not in case:
            u.context_restore(saved)
            finish_setup()
        else:
            assert get(PC)==0xa021dff4 and get(R0)==0
            for i in range(2):
                obj=channel+i*0x150
                assert read(obj+0x60)==(720<<16)|1280
                assert read(obj+0x64)==1 and read(read(obj+0x68))==0x100+i
        suspended=case.endswith('_suspended')
        seed_waiter(u,put,worker,suspended)
        run(0xa021dff4,loop)
        assert len(messages)==3 and read(flags)==0
        verify_delivery(u,read,worker,messages[2],suspended)
        if suspended:
            run(loop,dispatch)
            assert get(R0)==0xffffffff and not callbacks and read(flags)==0
            assert len(messages)==3 and read(outer+8)==0
            print('PASS delayed suspend prevented ready-list insertion and start')
            return
        assert u.mem_read(channel+0x150+9,1)==b'\x00'
        ready_primary()
        run(loop,dispatch)
        if case.endswith('_no_progress'):
            assert returns==[0,0xffffffff,0,0xffffffff] and len(messages)==4
            assert read(SLOT+36)!=0 and read(flags)==0 and not callbacks
            assert len(stop_posts)==1 and read(outer+8)==0
            print('PASS restart without new secondary progress did not publish success')
            return
        assert returns==[0,0xffffffff,0,0]+([0] if case.endswith('_txn_native') else []) and len(messages)==4
        assert callbacks==[(0x10010001,manager,0)] and read(flags)==0x100000
        assert read(outer+8)==0 and read(SLOT+40)==0
        print('PASS automatic ARM rollback, explicit restart with modeled setup')
        return
    run(0xa0113808,loop)
    assert messages==[struct.pack('<4I',0,channel,0x80000000,0)]
    assert read(outer+12)==manager and read(inner+12)==0
    if case in ('worker_ok','worker_error','worker_nested','contention'):
        # Pause the worker just after lock acquisition, before hardware setup.
        saved=u.context_save()
        current=worker
        setreg(SP,0xa1fe0000)
        u.mem_write(get(SP)+0x18,messages[0])
        run(0xa046ec5c,0xa046cf68)
        assert read(inner+12)==worker and read(channel+8) & 0xff00==0
        if case.startswith('worker_'):
            # Synthetic stream list. Exercise the ARM control flow,
            # with hardware calls returning success or an injected error.
            put(channel+0x64,0)
            for delta in (0x150,0x2a0):
                u.mem_write(channel+delta+0x10,bytes(0x38))
                put(channel+delta+12,read(channel+12)^1)
            calls=[]
            def hardware(cpu,pc,size,data):
                assert read(inner+12)==worker
                calls.append(pc)
                setreg(R0,0xffffffff if case=='worker_error' else 0)
                setreg(PC,get(LR))
            for addr in (0xa02c32c8,0xa0471af0,0xa0471abc,0xa0471b78,
                         0xa02c598c,0xa04718a4,0xa02d2878):
                u.hook_add(UC_HOOK_CODE,hardware,begin=addr,end=addr)
            if case=='worker_nested':
                desc, lock = 0xa1710000, 0xa19ca020
                u.mem_write(desc,bytes(0x500))
                put(channel+0x64,1)
                put(channel+0x68,desc)
                put(desc+4,desc+0x100)
                put(desc+0x100,desc+0x200)
                u.mem_write(lock,bytes(0x38))
                put(lock+8,1)
                put(lock+12,0xa1720000)
                run(0xa046cf68,0xa046d24c)
                assert get(R0)==lock and get(R1)==0xffffffff
                run(0xa046d24c,0xa03be540)
                assert read(worker+0x30)==13 and read(worker+0x70)==lock
                assert read(inner+12)==worker and read(outer+12)==manager
                assert u.mem_read(channel+9,1)==b'\x00'
                print('PASS nested worker wait, state D differs from REC-05')
                return
            run(0xa046cf68,0xa046d670)
            assert calls[0]==0xa02c32c8 and calls[-2:]==[0xa02c598c,0xa04718a4]
            assert read(inner+12)==worker and u.mem_read(channel+9,1)==b'\x00'
            run(0xa046d670,0xa046d6f4)
            assert read(inner+12)==0 and u.mem_read(channel+9,1)==b'\x01'
            print('PASS',case,'zero streams, state 1, unlocked')
            return
        current=manager
        u.context_restore(saved)
        if bounded:
            run(loop,0xa019db34)
            assert returns==[0xffffffff] and len(sleeps)==500 and attempts==[worker]*500
            assert read(inner+12)==worker and read(inner+8)==1 and read(outer+8)==0
            assert not callbacks and read(flags)==0 and read(manager+0x30)!=13
            print('PASS busy channel preserved worker lock, manager returned')
            return
        run(0xa046eb04,0xa03be540)
        assert read(manager+0x30)==13 and read(manager+0x70)==inner
        assert read(outer+12)==manager and read(inner+12)==worker
        assert not sleeps and not callbacks and read(flags)==0
        print('PASS manager waits on channel mutex before first sleep, outer held')
        return
    if case=='recursive':
        assert read(outer+8)==2
    if case=='last_ready':
        put(inner+8,1)
        put(inner+12,worker)
    if case=='ready' or case.startswith('partial'):
        ready_primary()
    run(loop,0xa019db34)
    if case.startswith('partial'):
        assert returns==[0,0xffffffff] and len(messages)==2
        assert struct.unpack('<4I',messages[1])==(0,channel+0x150,0x80000000,0)
        assert not callbacks and read(flags)==0 and read(outer+8)==0
        assert u.mem_read(channel+9,1)==b'\x02' and len(attempts)==1
        check_failed_stop()
        if case!='partial':
            channel_stop(case=='partial_dsp_error')
            if teardown:
                assert read(0xa13c8224)==pipe and not read(SLOT+8)
                releasing=True
                if case=='partial_free_busy':
                    put(channel+0x150+0x18,1)
                    put(channel+0x150+0x1c,worker)
                elif case=='partial_free_active':
                    u.mem_write(channel+0x150+9,b'\x02')
                elif case=='partial_free_pending':
                    put(SLOT+8,2)
                elif case=='partial_free_pipe':
                    u.mem_write(pipe+7,b'\x01')
                setreg(LR,end)
                run(0xa021e658,end)
                if case in ('partial_free_busy','partial_free_active','partial_free_pending','partial_free_pipe'):
                    assert get(R0)==0xffffffff and not released and not services
                    assert u.mem_read(pipe+4,2)==b'\x01\x01'
                    assert read(0xa13c8224)==pipe and [read(k) for k in keys]==[channel,channel+0x150]
                    print('PASS',case,'no destructive teardown')
                    return
                assert get(R0)==0
                verify_release()
                print('PASS partial rollback released both descriptors')
                return
            assert len(stop_posts)==(2 if case=='partial_second_ticket' else 1) and not callbacks
            print('PASS',case,'only first channel received stop')
            return
        print('PASS partial launch reproduced: first still ready, second rejected')
        return
    ready = case in ('ready','last_ready') or (case=='sample500' and bounded)
    assert returns==[0 if ready else 0xffffffff]
    if case=='last_ready':
        assert attempts==[worker]*499+[0] and read(inner+8)==0
    if case=='late':
        assert u.mem_read(channel+9,1)==b'\x02' and len(attempts)==500
    assert len(sleeps)==(1 if case=='ready' else 500)
    if propagate and not ready:
        assert len(app)==1 and not callbacks and read(flags)==0
        assert read(outer+12)==(manager if case=='recursive' else 0)
        assert read(outer+8)==int(case=='recursive')
        if case in ('pending_zero','stale_ack','wrong_channel','wrap','late_ack'):
            # A zero sample cannot acknowledge a stop still sitting behind
            # the original start. Neither queue entry has been dispatched.
            assert u.mem_read(channel+9,1)==b'\x00' and len(messages)==1
            stopping=True
            put(0xa19c71a8,0)
            if case=='wrap':
                put(SLOT,0xffffffff)
            if case=='stale_ack':
                put(SLOT,9)
                put(SLOT+4,9)
            setreg(R0,0xa13c82d8)
            setreg(R1,0xc0000000)
            setreg(LR,end)
            if case in ('stale_ack','wrong_channel'):
                run(0xa046e48c,0xa046e4f0)
                saved=u.context_save()
                setreg(SP,0xa1fe0000)
                msg=struct.pack('<4I',1,channel if case=='stale_ack' else channel+0x150,
                                0xc0000000,9 if case=='stale_ack' else 1)
                inject_stop_reference()
                u.mem_write(get(SP)+0x18,msg)
                run(0xa046ec5c,0xa046ec44)
                u.context_restore(saved)
                run(0xa046e4f0,end)
            else:
                run(0xa046e48c,end)
            if ack:
                assert get(R0)==0xffffffff
                if case=='wrap':
                    assert not stop_posts and not stop_delays and read(SLOT)==0xffffffff
                    print('PASS refused ticket wrap')
                    return
                assert len(stop_delays)==500 and len(stop_posts)==1
                assert read(SLOT+8)==read(SLOT)!=0 and read(SLOT+4)!=read(SLOT)
                if case=='late_ack':
                    current=worker
                    setreg(SP,0xa1fe0000)
                    u.mem_write(get(SP)+0x18,stop_posts[0])
                    u.mem_write(channel+0x44,b'\x01')
                    run(0xa046ec5c,0xa046ec44)
                    assert read(SLOT+4)==1 and read(SLOT+8)==1
                    current=manager
                for entry in (0xa046eaa4,0xa04704fc,0xa046e48c):
                    setreg(R0,0xa13c82d8)
                    setreg(R1,0xc0000000)
                    setreg(LR,end)
                    run(entry,end)
                    assert get(R0)==0xffffffff and len(stop_posts)==1 and len(messages)==1
                print('PASS',case,'unconfirmed stop quarantined')
                return
            assert get(R0)==0 and stop_delays==[1] and len(stop_posts)==1
            assert not hardware_status and read(inner+8)==0
            print('PASS pending_zero reproduced premature stop success before dispatch')
            return
        if case in ('late_clean','fresh_ready'):
            assert u.mem_read(channel+9,1)==b'\x00'
            u.mem_write(channel+9,b'\x02')
            complete_primary_start()
            channel_stop()
            setreg(R0,pipe)
            setreg(R1,0x80000000)
            setreg(LR,end)
            run(0xa045c200,end)
            if case=='fresh_ready':
                assert get(R0)==0 and returns==[0xffffffff,0] and len(attempts)==502
                assert callbacks==[(0x10010001,manager,0)] and read(outer+8)==0
                print('PASS fresh_ready retry saw new transition after cleanup')
                return
            assert get(R0)==0xffffffff and returns==[0xffffffff]*2
            assert len(attempts)==1000 and not callbacks and read(outer+8)==0
            print('PASS late_clean retry without new worker progress timed out')
            return
        if case in ('late','after_return'):
            # Direct pipe retry with no teardown, intentionally leave the
            # previous channel ready. No worker runs during this retry.
            if case=='after_return':
                assert u.mem_read(channel+9,1)==b'\x00'
                u.mem_write(channel+9,b'\x02')
            check_failed_stop()
            setreg(R0,pipe)
            setreg(R1,0x80000000)
            setreg(LR,end)
            run(0xa045c200,end)
            assert get(R0)==0 and returns==[0xffffffff,0] and len(messages)==2
            assert callbacks==[(0x10010001,manager,0)] and len(attempts)==501
            print('Observed stale ready accepted on direct pipe retry without teardown')
        print('PASS',case,'method error propagated, no callback or REC flag')
        return
    assert len(app)==2 and app[1][1]==0
    assert callbacks==[(0x10010001,manager,0)],callbacks
    assert read(outer+12)==(manager if case=='recursive' else 0)
    assert read(outer+8)==int(case=='recursive') and read(flags)==0x100000
    print('PASS',case,'polls',len(sleeps),'method',hex(returns[0]),'callback before unlock, REC flag set')
    if image is not None:
        u.context_restore(dispatch_context)
        app.pop(0)
        u.ctl_flush_tb()
        run(0xa019da24,0xa0113808)
        assert (get(R0),get(R1),get(R2)) == app[0][0][:3]
        return u


if __name__ == '__main__':
    from pipe_unlock import fix_pipe_unlock, fix_rec_start, propagate_start_error, bound_start_wait, bound_channel_stop
    if not __debug__:
        raise RuntimeError('assertions required')
    original = raw
    for variant,raw in [('stock',original),('unlock',fix_pipe_unlock(original)),
                        ('guard',fix_rec_start(original)),
                        ('propagate',propagate_start_error(original)),
                        ('bounded',bound_start_wait(original)),
                        ('stop',bound_channel_stop(original))]:
        bounded = variant in ('bounded','stop')
        fixed, guarded = variant!='stock', bounded or variant in ('guard','propagate')
        print(variant, hashlib.sha256(raw).hexdigest())
        for name in ('ready','timeout','send_error','contention','null_handle','invalid_pipe','unsupported_mode','full','recursive','filtered','sample500'):
            trial(name, fixed, guarded=guarded, propagate=bounded or variant=='propagate', bounded=bounded)
        for name in ('null_handle','invalid_pipe','unsupported_mode'):
            trial(name, fixed, nested=True, guarded=guarded, bounded=bounded)
        for name in ('worker_ok','worker_error','worker_nested'):
            trial(name, fixed, bounded=bounded)
        if bounded:
            for name in ('last_ready','late','after_return','partial','async_ok','async_error',
                         'partial_clean','partial_dsp_error','late_clean','fresh_ready','pending_zero'):
                trial(name, fixed, guarded=True, propagate=True, bounded=True, stop_patch=variant=='stop')
        if variant=='stop':
            for name in ('partial_stop_busy','partial_stop_full'):
                trial(name, fixed, guarded=True, propagate=True, bounded=True, stop_patch=True)
    if '--ack' in sys.argv:
        if '--linked' in sys.argv:
            from rtos_link import integrated
            raw=integrated(original)
            print('Integrated RTOS',hashlib.sha256(raw).hexdigest())
            for name in ('ready','timeout','send_error','contention','null_handle',
                         'invalid_pipe','unsupported_mode','full','recursive','filtered','sample500'):
                trial(name,True,guarded=True,propagate=True,bounded=True)
            raw=bound_channel_stop(original)
        print('Stop ticket regression variants')
        for name in ('pending_zero','stale_ack','wrong_channel','wrap','late_ack',
                     'partial_clean','partial_dsp_error','late_clean','fresh_ready',
                     'partial_stop_busy','partial_stop_full','partial_last_poll','partial_duplicate',
                     'partial_second_ticket'):
            trial(name, fixed=True, guarded=True, propagate=True, bounded=True, stop_patch=True, ack=True)
        for name in ('rec_pending','rec_inactive','rec_full','rec_timeout','rec_unknown',
                     'rec_retry','rec_late','rec_changed','rec_success','rec_rebound','rec_reject_twice','rec_dsp_error'):
            trial(name, fixed=True, guarded=True, propagate=True, bounded=True,
                  stop_patch=True, ack=True, recovery=True)
        for name in ('rec_free','partial_free','rec_free_callback_base','rec_free_callback',
                     'rec_free_suspend_base','rec_free_suspend','rec_free_aux_base','rec_free_aux',
                     'partial_free_busy','partial_free_active','partial_free_pending','partial_free_pipe'):
            trial(name, fixed=True, guarded=True, propagate=True, bounded=True,
                  stop_patch=True, ack=True, recovery=name.startswith('rec'))
        for suffix in ('_normal','_uncertain','_timeout','_rebound','_stop_full','_dsp',
                       '_callback','_setup','_no_progress','','_empty26','_busy0','_busy1','_leak0','_leak1',
                       '_missing0','_missing1','_pipe_full','_suspended',
                       '_txn_ok','_txn_busy0','_txn_busy1','_txn_busy2','_txn_running',
                       '_txn_held0','_txn_held1','_txn_held2','_txn_held3',
                       '_txn_missing0','_txn_missing1','_txn_pipe_full','_txn_bind_error')+(('_txn_bind_first','_txn_existing','_txn_native') if '--linked' in sys.argv else ()):
            trial('partial_free_auto'+suffix,fixed=True,guarded=True,propagate=True,
                  bounded=True,stop_patch=True,ack=True)

