import hashlib, json, struct
from pathlib import Path

KERNEL = Path(r'\\wsl.localhost\Ubuntu-22.04\home\gleb\yi-build-stage2\webcam-stop.9wtP94\original\_part_lnx.a9s')
BASE = 0x40008000
TARGETS = {0x4049E688:'ppm2 string',0x4049E692:'mapping printk format',0x405576B8:'table pointer value',0x40557720:'PPM2 row name',0x405576D8:'mapping table base'}
OUT = Path('experiments/usb-mode/results/memory-kernel-20261216')
FDT = Path('experiments/usb-mode/results/memory-inventory-20261216/fdt-fixed.experimental.dtb')

def main():
    raw=KERNEL.read_bytes(); lows={}; mov=[]; literals=[]
    for off in range(0,len(raw)-3,4):
        word=struct.unpack_from('<I',raw,off)[0]; va=BASE+off; reg=(word>>12)&15
        imm16=((word>>4)&0xF000)|(word&0xFFF)
        if word&0x0FF00000==0x03000000: lows[reg]=(va,imm16)
        elif word&0x0FF00000==0x03400000 and reg in lows:
            low_at,low=((lows[reg][0],lows[reg][1]))
            target=(imm16<<16)|low
            if 0<va-low_at<=64 and target in TARGETS:
                mov.append(dict(low_at=hex(low_at),high_at=hex(va),register=f'r{reg}',target=hex(target),meaning=TARGETS[target],distance=va-low_at))
        if word in TARGETS: literals.append(dict(at=hex(va),value=hex(word),meaning=TARGETS[word]))
    info=dict(file=str(KERNEL),size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),load_base=hex(BASE),targets={hex(k):v for k,v in TARGETS.items()},movw_movt=mov,literal_words=literals,static_map_rows=[],runtime_ppm2_from_fdt=None,ttbcr_ttbr1_writes=[],ttbcr_context_save_restore=dict(save_mrc=hex(0x400198e8),save_stm=hex(0x400198f8),restore_ldm=hex(0x4001991c),restore_mcr=hex(0x40019930),context_pointer_register='r0',context_offset=hex(0x14),save_source='MRC TTBCR -> r11/fp; STM {r6,r7,r8,r9,r10,r11} stores r11 at context + 0x14',restore_source='LDM {r6,r7,r8,r9,r10,r11} loads r11 from same context + 0x14; MCR writes TTBCR'))
    # The kernel iterates the nine 0x18-byte records based at 0x405576d8.
    table_off=0x54F6D8
    for i in range(7):
        off=table_off+i*0x18; name=raw[off:off+8].split(b'\0',1)[0].decode('ascii','replace')
        fields=struct.unpack_from('<IIIIII',raw,off)
        info['static_map_rows'].append(dict(index=i,file_offset=hex(off),va=hex(BASE+off),name=name,words=[hex(x) for x in fields],virtual_start=hex(fields[2]),physical_pfn=hex(fields[3]),physical_start=hex(fields[3]<<12),length_bytes=hex(fields[4]),memory_type=fields[5],active=bool(fields[4])))
    if FDT.exists():
        from inspect_fdt import memory_summary
        fdt=FDT.read_bytes(); values=memory_summary(fdt); ppm=values['/ppm2']; phys=int(ppm['start'],16); size=int(ppm['size'],16)
        info['runtime_ppm2_from_fdt']=dict(file=str(FDT),sha256=hashlib.sha256(fdt).hexdigest(),fdt_node=ppm,linux_memory_node=values['/memory'],bootargs=values['chosen_bootargs'],parser_result=dict(virtual_start=hex(0xA0000000+phys),physical_pfn=hex(phys>>12),physical_start=hex(phys),length_bytes=hex(size),length_pages=hex(size>>12),memory_type=9,physical_end=hex(phys+size)))
    log=['Exact Linux raw inspection',f'File: {KERNEL}',f'Size: {len(raw)}',f'SHA-256: {info["sha256"]}',f'Load VA: {BASE:#x}', '', 'MOVW/MOVT candidates:']
    log += [f'{h["low_at"]} MOVW -> {h["high_at"]} MOVT {h["register"]} = {h["target"]} ({h["meaning"]})' for h in mov]
    log += ['', 'Direct aligned literal words:']
    log += [f'{h["at"]}: {h["value"]} ({h["meaning"]})' for h in literals]
    log += ['', 'Seven static mapping records (stride 0x18):']
    for r in info['static_map_rows']: log.append(f'index {r["index"]} {r["name"]}: va={r["virtual_start"]} phys={r["physical_start"]} length={r["length_bytes"]} type={r["memory_type"]} active={r["active"]}')
    if info['runtime_ppm2_from_fdt']: log += ['', 'PPM2 record reconstructed from the saved RTOS-fixed FDT:', json.dumps(info['runtime_ppm2_from_fdt'],indent=2)]
    try:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM,CS_MODE_THUMB
        md=Cs(CS_ARCH_ARM,CS_MODE_ARM)
        thumb=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
        # ARM MCR p15,0,Rt,c2,c0,{1,2}; decode candidates, then retain only Capstone MCRs.
        for off in range(0,len(raw)-3,4):
            w=struct.unpack_from('<I',raw,off)[0]
            if w>>28==15 or w&0x0F100F10!=0x0E000F10 or ((w>>16)&15)!=2 or (w&15)!=0 or ((w>>21)&7)!=0 or ((w>>5)&7) not in (1,2): continue
            ins=list(md.disasm(raw[off:off+4],BASE+off))
            if len(ins)==1 and ins[0].mnemonic.startswith('mcr'):
                opc2=(w>>5)&7
                addr=BASE+off; reg=(w>>12)&15
                src=('context + 0x14: value captured by MRC TTBCR at 0x400198E8 and stored by STM at 0x400198F8' if addr==0x40019930 else 'zero set by MOV at 0x40542CD0' if addr==0x40542CDC else 'context + 0x04: value captured by MRC TTBR1 at 0x400198E4 and stored by STM at 0x400198F8' if addr==0x4001992C else 'not resolved')
                info['ttbcr_ttbr1_writes'].append(dict(mode='ARM',offset=hex(off),va=hex(addr),word=hex(w),register=f'r{reg}',register_value_source=src,register_source_window=[hex(BASE+max(0,off-32)),hex(BASE+off)],target='TTBCR' if opc2==2 else 'TTBR1',instruction=ins[0].mnemonic+' '+ins[0].op_str))
        # Thumb-2 coprocessor transfers are 32-bit and may start at any halfword offset.
        for off in range(0,len(raw)-3,2):
            h,l=struct.unpack_from('<HH',raw,off); w=(h<<16)|l
            if w&0xFF100F10!=0xEE000F10 or ((w>>16)&15)!=2 or (w&15)!=0 or ((w>>21)&7)!=0 or ((w>>5)&7) not in (1,2): continue
            ins=list(thumb.disasm(raw[off:off+4],BASE+off))
            if len(ins)==1 and ins[0].size==4 and ins[0].mnemonic.startswith('mcr'):
                opc2=(w>>5)&7
                info['ttbcr_ttbr1_writes'].append(dict(mode='Thumb',offset=hex(off),va=hex(BASE+off),word=hex(w),register=f'r{(w>>12)&15}',register_value_source='not determined by this instruction scan',register_source_window=[hex(BASE+max(0,off-32)),hex(BASE+off)],target='TTBCR' if opc2==2 else 'TTBR1',instruction=ins[0].mnemonic+' '+ins[0].op_str))
        log += ['', 'TTBCR / TTBR1 write candidates:']
        if not info['ttbcr_ttbr1_writes']: log.append('None found after ARM and Thumb instruction decoding.')
        for h in info['ttbcr_ttbr1_writes']:
            log += [f'{h["mode"]} {h["va"]} {h["instruction"]} => {h["target"]}, source {h["register"]} value unresolved; inspect {h["register_source_window"]}']
            start_va=max(BASE,int(h['va'],16)-32); end_va=int(h['va'],16)+8
            for ins in md.disasm(raw[start_va-BASE:end_va-BASE],start_va): log.append(f'  {ins.address:08x}: {ins.mnemonic:8} {ins.op_str}')
        for start_va,end_va,label in [(0x4052cc50,0x4052cd10,'PPM2 property parser / table field writes'),(0x4052cd0c,0x4052cd70,'static mapping table iteration and printk'),(0x4052b734,0x4052b7e0,'mapping descriptor construction'),(0x4001d62c,0x4001d720,'VA-to-physical translation checks including PPM2 row'),(0x400198d0,0x40019960,'TTBR1 / TTBCR context save and restore pair')]:
            log += ['',f'Disassembly {label} VA {start_va:#x}..{end_va:#x}:']
            for ins in md.disasm(raw[start_va-BASE:end_va-BASE],start_va): log.append(f'{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}')
    except ImportError as e: log += ['',f'Capstone unavailable: {e}']
    (OUT/'kernel_xrefs.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf-8')
    (OUT/'kernel_xrefs.log').write_text('\n'.join(log)+'\n',encoding='utf-8')
    print(json.dumps(info,indent=2))
if __name__=='__main__': main()
