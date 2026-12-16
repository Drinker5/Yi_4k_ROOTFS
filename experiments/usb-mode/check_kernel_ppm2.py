"""Exercise the raw kernel's PPM2 property parser and map walker against saved RTOS-fixed DTB data.
The FDT property accessor and map-construction side effects are stubbed; parser, strcmp, and walker execute as ARM.
"""
import hashlib, json, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC
from inspect_fdt import nodes, memory_summary

KERNEL=Path(r'\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\webcam-stop.9wtP94\original\_part_lnx.a9s')
FDT=Path('experiments/usb-mode/results/memory-inventory-20261216/fdt-fixed.experimental.dtb')
OUT=Path('experiments/usb-mode/results/memory-kernel-20261216/kernel_ppm2_emulation.json')
KERNEL_SHA='d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f'
FDT_SHA='57a2bbd9cb4d8adf3c6569521c02e78a8569696d6866b8ccec37ba93e54760e4'
BASE=0x40008000; MAP_START=0x40000000; MAP_SIZE=0x04000000; STACK=0x42000000; SENTINEL=0x43ff0000; FDT_DATA=0x43e00000
PPM2_PARSER=0x4052cc50; MAP_WALKER=0x4052cd0c; FLAT_PROP=0x4053c4d4; MAP_BUILDER=0x4052b734; PRINTK=0x403fcad4; TAIL=0x4053c350
MEMORY_SCAN=0x4053c754; FDT_READ_NUMBER=0x4053c708; ADD_MEMORY=0x4052a1a8

def main():
    kernel=KERNEL.read_bytes(); fdt=FDT.read_bytes()
    if hashlib.sha256(kernel).hexdigest()!=KERNEL_SHA: raise ValueError('kernel SHA-256 mismatch')
    if hashlib.sha256(fdt).hexdigest()!=FDT_SHA: raise ValueError('FDT SHA-256 mismatch')
    nd=nodes(fdt); props=nd['/ppm2']; summary=memory_summary(fdt)
    dev=props['device_type']; reg=props['reg']
    if len(reg)!=8: raise ValueError(f'expected 8-byte PPM2 reg, got {len(reg)}')
    phys,size=struct.unpack('>II',reg)
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM); uc.mem_map(MAP_START,MAP_SIZE); uc.mem_write(BASE,kernel)
    uc.mem_write(FDT_DATA,dev+b'\0'); uc.mem_write(FDT_DATA+0x100,reg)
    parser_calls=[]; maps=[]; logs=[]; phase={'mode':'parser'}
    def hook(emu,address,size_,user):
        if address==SENTINEL: emu.emu_stop(); return
        if address==FLAT_PROP and phase['mode']=='parser':
            name=emu.mem_read(emu.reg_read(UC_ARM_REG_R1),32).split(b'\0',1)[0].decode('ascii')
            ptr=FDT_DATA if name=='device_type' else FDT_DATA+0x100 if name=='reg' else 0
            parser_calls.append(dict(property=name,returned=hex(ptr),len_out=hex(emu.reg_read(UC_ARM_REG_R2))))
            emu.reg_write(UC_ARM_REG_R0,ptr)
            if name=='reg':
                outptr=emu.reg_read(UC_ARM_REG_R2)
                if outptr: emu.mem_write(outptr,struct.pack('<I',len(reg)))
            emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
        if address==MAP_BUILDER and phase['mode']=='walker':
            ptr=emu.reg_read(UC_ARM_REG_R0); count=emu.reg_read(UC_ARM_REG_R1)
            row=ptr-8; words=struct.unpack('<6I',emu.mem_read(row,24))
            maps.append(dict(row_va=hex(row),name=emu.mem_read(row,8).split(b'\0',1)[0].decode('ascii'),count=count,virtual_start=hex(words[2]),physical_pfn=hex(words[3]),physical_start=hex(words[3]<<12),length_bytes=hex(words[4]),memory_type=words[5]))
            emu.reg_write(UC_ARM_REG_R0,0); emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
        if address==PRINTK and phase['mode']=='walker':
            fmt=emu.reg_read(UC_ARM_REG_R0); logs.append(hex(fmt)); emu.reg_write(UC_ARM_REG_R0,0); emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
        if address==TAIL and phase['mode']=='walker':
            emu.reg_write(UC_ARM_REG_R0,0); emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
        if address==FLAT_PROP and phase['mode']=='memory_scan':
            name=emu.mem_read(emu.reg_read(UC_ARM_REG_R1),40).split(b'\0',1)[0].decode('ascii')
            phase['props'].append(name)
            ptr=FDT_DATA if name=='device_type' else FDT_DATA+0x100 if name=='reg' else 0
            emu.reg_write(UC_ARM_REG_R0,ptr)
            outptr=emu.reg_read(UC_ARM_REG_R2)
            if outptr: emu.mem_write(outptr,struct.pack('<I',len(phase['current']['reg']) if name=='reg' else 0))
            emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
        if address==FDT_READ_NUMBER and phase['mode']=='memory_scan':
            count=emu.reg_read(UC_ARM_REG_R0); ptrptr=emu.reg_read(UC_ARM_REG_R1)
            ptr=struct.unpack('<I',emu.mem_read(ptrptr,4))[0]; value=0
            for _ in range(count): value=(value<<32)|struct.unpack('>I',emu.mem_read(ptr,4))[0]; ptr+=4
            emu.mem_write(ptrptr,struct.pack('<I',ptr)); phase['number_index']+=1
            emu.reg_write(UC_ARM_REG_R0,value&0xffffffff); emu.reg_write(UC_ARM_REG_R1,(value>>32)&0xffffffff)
            emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
        if address==ADD_MEMORY and phase['mode']=='memory_scan':
            phase['add_calls'].append(dict(base=hex(emu.reg_read(UC_ARM_REG_R0)),size=hex(emu.reg_read(UC_ARM_REG_R2))))
            emu.reg_write(UC_ARM_REG_R0,0); emu.reg_write(UC_ARM_REG_PC,emu.reg_read(UC_ARM_REG_LR)); return
    uc.hook_add(UC_HOOK_CODE,hook)
    def init_call(start):
        uc.reg_write(UC_ARM_REG_SP,STACK); uc.reg_write(UC_ARM_REG_LR,SENTINEL); uc.reg_write(UC_ARM_REG_R0,0x42d00000); uc.reg_write(UC_ARM_REG_R1,0); uc.reg_write(UC_ARM_REG_R2,0); uc.reg_write(UC_ARM_REG_R3,0)
        uc.emu_start(start,SENTINEL,count=200000)
    init_call(PPM2_PARSER)
    result=uc.reg_read(UC_ARM_REG_R0)
    row=0x40557720; row_words=struct.unpack('<6I',uc.mem_read(row,24))
    pfn=phys>>12; expected=(0xA0000000+phys,pfn,size,9)
    actual=(row_words[2],row_words[3],row_words[4],row_words[5])
    if result!=1 or actual!=expected: raise AssertionError(dict(result=result,actual=actual,expected=expected))
    phase['mode']='walker'; init_call(MAP_WALKER)
    ppm2_map=next((x for x in maps if x['row_va']==hex(row)),None)
    if ppm2_map is None: raise AssertionError('walker did not submit PPM2 row to map builder')
    pages=[0x003D2000,0x003D4000,0x0064E000]
    mappings=[dict(physical=hex(p),kernel_va=hex((0xA0000000+p)),inside_ppm2=(phys<=p<phys+size)) for p in pages]
    if not all(x['inside_ppm2'] for x in mappings): raise AssertionError(mappings)
    memory_scans=[]
    uc.mem_write(0x40547be4,struct.pack('<II',1,1))
    for path in ['/ppm2','/memory']:
        current=nd[path]; current_reg=current['reg']; dtype=current['device_type']
        uc.mem_write(FDT_DATA,dtype+b'\0'); uc.mem_write(FDT_DATA+0x100,current_reg)
        phase.update(mode='memory_scan',current={'path':path,'reg':current_reg},props=[],decoded=list(struct.unpack('>II',current_reg)),number_index=0,add_calls=[])
        uc.reg_write(UC_ARM_REG_SP,STACK); uc.reg_write(UC_ARM_REG_LR,SENTINEL); uc.reg_write(UC_ARM_REG_R0,0x42d00000)
        uname_addr=FDT_DATA+0x200; uc.mem_write(uname_addr,path[1:].encode('ascii')+b'\0')
        uc.reg_write(UC_ARM_REG_R1,uname_addr); uc.reg_write(UC_ARM_REG_R2,1); uc.reg_write(UC_ARM_REG_R3,0)
        uc.emu_start(MEMORY_SCAN,SENTINEL,count=200000)
        memory_scans.append(dict(function=hex(MEMORY_SCAN),node=path,device_type=dtype.decode().rstrip('\0'),return_value=uc.reg_read(UC_ARM_REG_R0),properties_queried=phase['props'],allocator_add_calls=phase['add_calls']))
    ppm=next(x for x in memory_scans if x['node']=='/ppm2'); mem=next(x for x in memory_scans if x['node']=='/memory')
    if ppm['return_value']!=0 or ppm['allocator_add_calls'] or mem['allocator_add_calls']!=[dict(base='0x3ca00000',size='0x3600000')]: raise AssertionError(memory_scans)
    result_obj=dict(kernel=dict(path=str(KERNEL),size=len(kernel),sha256=hashlib.sha256(kernel).hexdigest(),base=hex(BASE)),fdt=dict(path=str(FDT),size=len(fdt),sha256=hashlib.sha256(fdt).hexdigest(),ppm2=dict(device_type=dev.decode().rstrip('\0'),start=hex(phys),size=hex(size),end=hex(phys+size)),linux_memory=summary['/memory'],bootargs=summary['chosen_bootargs']),parser=dict(function=hex(PPM2_PARSER),flat_property_calls=parser_calls,strcmp_executed_at=hex(0x402000e4),return_value=result,row_va=hex(row),row_words=[hex(x) for x in row_words],row_fields=dict(virtual_start=hex(row_words[2]),physical_pfn=hex(row_words[3]),physical_start=hex(row_words[3]<<12),length_bytes=hex(row_words[4]),memory_type=row_words[5])),walker=dict(function=hex(MAP_WALKER),loop_entry_count=6,submitted_rows=maps,printk_calls=len(logs),ppm2_submission=ppm2_map),early_linux_memory_filter=dict(memory_scans=memory_scans,interpretation='device_type=ppm2 returns 0 and does not reach add_memory; device_type=memory decodes reg and reaches add_memory with its base and size'),patch_pages=mappings,limits='ARM PPM2 parser, map walker, and early memory filter execute; flat-FDT property reads, map descriptor insertion, printk, and add_memory side effects are stubbed. This proves exclusion by the exact device_type branch, without executing memblock internals.')
    OUT.write_text(json.dumps(result_obj,indent=2)+'\n',encoding='utf-8'); print(json.dumps(result_obj,indent=2))
if __name__=='__main__': main()
