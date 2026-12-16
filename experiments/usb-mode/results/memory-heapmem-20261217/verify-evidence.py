import hashlib,json
from pathlib import Path
root=Path(__file__).parent
stock=Path('F:/TEMP/opencode/yi-handoff-19b-libs/_part_lrtos.a9s').read_bytes()
patched=Path('F:/TEMP/opencode/yi-rtos-523634af.experimental.a9s').read_bytes()
assert hashlib.sha256(stock).hexdigest()=='c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141'
assert hashlib.sha256(patched).hexdigest()=='523634af1198d5929cd7e5542fde6e5e95c16016d26789c72fd21ff56acae4c7'
checks=[]
known_hooks={0x36F034:0xA03D2F78,0x36F064:0xA03D2FC0,0x36F068:0xA03D2C18,0x36F07C:0xA03D2BE4}
for path in sorted(root.glob('*.json')):
 item=json.loads(path.read_text(encoding='utf-8'))
 if not isinstance(item,dict):continue
 item=item.get('structuredContent',{})
 if 'hex' not in item:continue
 off=int(item['address'],16);data=bytes.fromhex(item['hex'])
 assert stock[off:off+len(data)]==data,path
 changed=[]
 for pos in range(0,len(data),4):
  if patched[off+pos:off+pos+4]==data[pos:pos+4]:continue
  at=off+pos
  assert path.name=='late-mode-wrapper-bytes.json' and at in known_hooks,path
  word=int.from_bytes(patched[at:at+4],'little');delta=word&0xFFFFFF
  if delta&0x800000:delta-=0x1000000
  assert word>>24==0xEA and 0xA0100000+at+8+delta*4==known_hooks[at]
  changed.append(dict(offset=hex(at),destination=hex(known_hooks[at])))
 checks.append(dict(file=path.name,offset=hex(off),size=len(data),known_hook_changes=changed))
assert len(checks)>=12
manifest=dict(stock_sha256=hashlib.sha256(stock).hexdigest(),rtos_sha256=hashlib.sha256(patched).hexdigest(),byte_checks=checks,files=[dict(file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(root.iterdir()) if p.is_file() and p.name!='evidence-manifest.json'])
(root/'evidence-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(f'PASS: {len(checks)} Ghidra windows verified; four known wrapper hooks accounted for; {len(manifest["files"])} files hashed')
