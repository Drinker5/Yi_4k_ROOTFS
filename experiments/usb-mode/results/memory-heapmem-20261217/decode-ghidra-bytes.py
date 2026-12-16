import json,sys
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM
p=Path(__file__).parent
d=json.loads((p/sys.argv[1]).read_text())['structuredContent']
c=Cs(CS_ARCH_ARM,CS_MODE_ARM)
text='\n'.join(f'{i.address:08x} {i.mnemonic} {i.op_str}' for i in c.disasm(bytes.fromhex(d['hex']),0xa0100000+int(d['address'],16)))+'\n'
(p/(Path(sys.argv[1]).stem+'.txt')).write_text(text)
print(text)
