import ctypes as C
import importlib, struct, sys, unittest, os
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_SP)
r = importlib.import_module("compare")
h = r.h
lib = None if os.environ.get("YI_ARM_ELF") else C.CDLL(os.environ["YI_DLL"])

class Choice(C.Structure):
    _fields_ = [("selected", C.c_int), ("active", C.c_uint64),
                ("last", C.c_uint64), ("boot", C.c_int),
                ("absent", C.c_int), ("idle", C.c_int)]
P = C.POINTER(Choice)
if lib is not None:
    lib.usb_choice_init.argtypes = [P]
    lib.usb_choice_confirm_boot.argtypes = [P, C.c_int, C.c_int, C.c_int]
    lib.usb_choice_select.argtypes = [P, C.c_int]
    lib.usb_choice_attach.argtypes = [P, C.c_uint64]
    for n in ("usb_choice_confirm_boot","usb_choice_select","usb_choice_attach"):
        getattr(lib,n).restype = C.c_int

class Integration(r.Routes):
    def run_to(self,start,stop):
        if self.bound:
            return super().run_to(start,stop)
        def stop_at(cpu,pc,size,data):
            cpu.emu_stop()
        hk = self.cpu.hook_add(UC_HOOK_CODE,stop_at,begin=stop,end=stop)
        try:
            self.cpu.emu_start(start,stop,count=20000)
        finally:
            self.cpu.hook_del(hk)
        if self.cpu.reg_read(UC_ARM_REG_PC) != stop:
            print("last pc",self.lastpc[-30:],"counts",self.counts)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC),stop,"instruction budget exceeded")
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def setUp(self):
        self.choice = Choice()
        if lib is not None:
            lib.usb_choice_init(C.byref(self.choice))
        self.policy_trace = []
        self.menu_trace = []
        self.adapt = False
        self.lastpc = []
        self.counts = {}
        self.mode = 0
        super().setUp()
        # A proposed fourth row, as in rtos-ui-model; no image file is changed.
        self.word(0xA0FBC260, 0x2C)
        self.cpu.mem_write(0xA0FBC19E, b"\x01")

    def ret(self, v=0):
        self.cpu.reg_write(UC_ARM_REG_R0, v)
        self.cpu.reg_write(UC_ARM_REG_PC,self.cpu.reg_read(UC_ARM_REG_LR))

    def hook(self,cpu,pc,size,data):
        if hasattr(self,"lastpc"):
            self.lastpc.append(hex(pc))
            if len(self.lastpc)>40: del self.lastpc[0]
            if pc in (0xA04B31A8,0xA04B31B4,0xA03BC320,0xA04B3294,0xA04B33A8):
                self.counts[hex(pc)] = self.counts.get(hex(pc),0)+1
        r0,r1,r2 = (cpu.reg_read(x) for x in
                    (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2))
        if pc in (0xA0138F84,0xA013B520,0xA01385A4,0xA013872C,
                  0xA0134D9C,0xA0169A60):
            self.menu_trace.append((hex(pc),r0,r1))
        if pc == 0xA0169A60 and r0 == 3:
            if hasattr(self, "sandbox_bridge"):
                self.sandbox_bridge("post")
                self.ret(0)
                return
            if lib is None:
                raise RuntimeError("ARM queue bridge is missing")
            result = lib.usb_choice_select(C.byref(self.choice),1)
            self.policy_trace.append(("select_webcam",result))
            self.ret()
            return
        if pc == 0xA0192554 and self.adapt:
            stored = cpu.reg_read(UC_ARM_REG_R4)
            if hasattr(self, "sandbox_bridge"):
                action = self.sandbox_bridge("connect")
                self.assertEqual(action, 2)
                cpu.reg_write(UC_ARM_REG_R4,3)
                return
            if lib is None:
                raise RuntimeError("ARM mode bridge is missing")
            action = lib.usb_choice_attach(C.byref(self.choice),1)
            self.assertIn(action,(1,2))
            effective = {1:stored,2:3}[action]  # C action -> native USBMode
            cpu.reg_write(UC_ARM_REG_R4,effective)
            self.policy_trace.append(("attach",action,"stored",stored,"effective",effective))
        if pc == 0xA0154954:
            value = cpu.mem_read(h.PREF+0x137,1)[0]
            names = (b"storage",b"uart_car",b"led")
            if r0: cpu.mem_write(r0,bytes([value]))
            if r1: cpu.mem_write(r1,names[value]+b"\0")
            self.ret()
            return
        if pc in (0xA04F9744,0xA04F95D0):
            a = bytes(cpu.mem_read(r0,128)).split(b"\0",1)[0]
            b = bytes(cpu.mem_read(r1,128)).split(b"\0",1)[0]
            self.ret(int(a != b))
            return
        if pc == 0xA04F8DEC:
            cpu.mem_write(r0, bytes([r1&255])*r2)
            self.ret(r0)
            return
        if pc in (0xA0131504,0xA01321C0,0xA01988F8,0xA0198A2C,
                  0xA018C6D8,0xA01453F8,0xA0155800):
            self.ret()
            return
        super().hook(cpu,pc,size,data)

    def menu(self):
        u=self.cpu
        previous = u.context_save()  # independent task registers; shared RAM is retained
        u.reg_write(UC_ARM_REG_SP,h.STACK-0x20000)
        u.reg_write(UC_ARM_REG_LR,h.RETURN)
        for reg,val in ((UC_ARM_REG_R0,0x20),(UC_ARM_REG_R1,0x237),
                        (UC_ARM_REG_R2,0),(UC_ARM_REG_R3,0)):
            u.reg_write(reg,val)
        u.emu_start(0xA0138F84,h.RETURN,count=20000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC),h.RETURN)
        u.context_restore(previous)

    def trial_integrated(self,choose):
        self.setUp()
        prefs = bytes(self.cpu.mem_read(h.PREF,512))
        sector = self.sector
        self.assertEqual(self.read(h.USB_FLAGS)&4,0)
        self.assertEqual(self.poll_vbus(False),100)
        self.assertEqual(self.messages,[])
        # Trusted model-boundary inputs, not inferred proofs from one VBUS poll.
        self.assertEqual(lib.usb_choice_confirm_boot(C.byref(self.choice),1,1,1),1)
        before = list(self.visits)
        if choose:
            usb_before = bytes(self.cpu.mem_read(0xA1A49500,0x180))
            self.menu()
            usb_after = bytes(self.cpu.mem_read(0xA1A49500,0x180))
            print("usb state changed by menu",[(hex(0xA1A49500+i),a,b)
                  for i,(a,b) in enumerate(zip(usb_before,usb_after)) if a!=b][:30])
            print("sleep stub",self.stubs.get(0xA03BC320,"no"),"sleep bytes",
                  bytes(self.cpu.mem_read(0xA04B31B4,4)).hex())
            self.assertEqual(self.policy_trace,[("select_webcam",1)])
            self.assertEqual(self.visits,before)
            self.assertEqual(self.messages,[])
            self.assertEqual(self.read(h.USB_FLAGS)&4,0)
        self.assertEqual(bytes(self.cpu.mem_read(h.PREF,512)),prefs)
        self.assertEqual(self.sector,sector)
        self.assertEqual(self.poll_vbus(True),100)
        self.assertEqual(self.messages,[(h.CONNECT,0,0)])
        self.adapt = self.bound = True
        self.dispatch(self.messages.pop(0))
        expected = 0xA04B6050 if choose else 0xA04B4D68
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC),expected)
        self.assertEqual(bytes(self.cpu.mem_read(h.PREF,512)),prefs)
        self.assertEqual(self.sector,sector)
        print("selected",choose,"trace",self.visits[len(before):],
              "policy",self.policy_trace, "menu", self.menu_trace)
        if choose:
            self.assertNotIn(("0xa04b4d68","0x1"),self.visits)
        # On default Files state, a fresh Webcam event is rejected after attach.
        self.adapt = False
        n = len(self.policy_trace)
        self.menu()
        if not choose:
            self.assertEqual(self.policy_trace[-1],("select_webcam",0))
        else:
            self.assertEqual(len(self.policy_trace),n)  # GUI filters identical selection
        self.assertEqual(bytes(self.cpu.mem_read(h.PREF,512)),prefs)
        self.assertEqual(self.sector,sector)
        print("attached menu",self.policy_trace[n:])

    def test_integration(self):
        for choose in (False,True):
            self.trial_integrated(choose)

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0],"-v","Integration.test_integration"])
