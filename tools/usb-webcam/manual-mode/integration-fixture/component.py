import importlib,sys,unittest
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
                               UC_ARM_REG_R3,UC_ARM_REG_PC,UC_ARM_REG_SP)
from unicorn import UcError
i=importlib.import_module("integration")
h=i.h
PRIMARY,SECONDARY=0xA0FD7114,0xA0FE7220

class Component(i.Integration):
    def setUp(self):
        self.phase=False
        self.events=[]
        super().setUp()
        self.cpu.mem_map(0xC1100000,0x1AF00000)
        self.cpu.mem_map(0xA2100000,0x1000000)
        del self.stubs[0xA022EE88]
        del self.stubs[0xA04B2CAC]

    def hook(self,cpu,pc,size,data):
        if self.phase and pc in (0xA0187650,0xA018766C,0xA01E66F4,0xA01E6704,
             0xA01E670C,0xA04B2EE0,0xA022EE88,0xA029A7D8,0xA03BC6DC,
             0xA03C3448,0xA029A808,0xA022EF58,0xA04B2F08,0xA04B30B8,
             0xA04B15E8,0xA04B166C,0xA04B30BC,0xA04B8E9C,0xA04AFDEC):
            self.events.append((hex(pc),tuple(hex(cpu.reg_read(x)) for x in
                              (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3))))
        if self.phase and pc==0xA04B8E9C:
            cpu.emu_stop()  # UDC/PHY MMIO & task state is not in this component fixture
            return
        super().hook(cpu,pc,size,data)

    def run_to(self,start,stop):
        if not self.phase:
            return super().run_to(start,stop)
        try:
            self.cpu.emu_start(start,stop,count=3000000)
        except UcError as e:
            print("STOP",str(e),"pc",hex(self.cpu.reg_read(UC_ARM_REG_PC)),
                  "events",self.events)
            raise
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC),stop,
                         "instruction budget or missing external state")
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def test_pool_writer_allocator_and_usbx(self):
        self.phase=True
        self.call(0xA018756C,stop=0xA0187670)
        self.assertEqual((self.read(PRIMARY),self.read(SECONDARY)),(0x42595445,0x42595445))
        # Separate post-boot component seam: actual stock writer, with stock objects.
        self.assertEqual(self.call(0xA01E66F4,PRIMARY,SECONDARY),0)
        self.assertEqual((self.read(0xA13A23E4),self.read(0xA13A23F0)),(PRIMARY,SECONDARY))
        # Boot fixture previously ran USB setup while pools were absent; replay its
        # actual wiring call from 0xa022f0c4..cc, without writing the globals.
        self.assertEqual(self.call(0xA04B2EE0,self.read(0xA13A23E4),
                                  self.read(0xA13A23F0)),0)
        print("pool wiring",hex(self.read(0xA1A49508)),hex(self.read(0xA1A4950C)))
        # Actual callback from VBUS, stop before the unmodeled UDC path.
        self.call(0xA022EE88,stop=0xA04B8E9C)
        print("events",self.events)
        ptr=self.read(0xA1A454CC)
        block=self.read(0xA142F61C)
        aligned=(block+0x1f)&~0x1f
        print("STOP UDC start; raw",hex(block),"aligned",hex(aligned),"USBX",hex(ptr),
              "difference",hex(ptr-aligned) if ptr>=aligned else "invalid")
        self.assertNotEqual(block,0)
        self.assertEqual(ptr,aligned+0x358)
        self.assertEqual(self.read(ptr+0x75c),0)
        self.assertNotIn("0xa04afdec",[x[0] for x in self.events])

if __name__=="__main__":
    unittest.main(argv=[sys.argv[0],"-v","Component.test_pool_writer_allocator_and_usbx"])
