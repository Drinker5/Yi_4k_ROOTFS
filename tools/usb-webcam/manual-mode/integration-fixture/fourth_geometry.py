import hashlib,runpy,struct,os
from pathlib import Path
from unicorn.arm_const import UC_ARM_REG_R3

# This existing component fixture creates real pool/compositor objects; its
# documented ROMFS reads are mocked and ctx+8 uses an explicit layout binding.
g=runpy.run_path(str(Path(__file__).with_name("geometry_bound.py")))
x,u,ctx=g["x"],g["u"],g["ctx"]
rd,w=x.read,x.word
usb=0xA06A3C98
auto=0xA06A2B68+9*100
stock_usb=bytes(u.mem_read(usb,100))
stock_auto=bytes(u.mem_read(auto,100))
assert rd(usb+0x54)==3 and rd(auto+0x54)==4

# Private table copy and local-only resource association; stock tables are untouched.
scratch=g["scratch"]
table=scratch+0x9000
opts=scratch+0xB000
testhdr=scratch+0xB100
asset=Path(os.environ["YI_ASSET_DIR"])
rle=(asset/"test-indices.rle").read_bytes()
mask=(asset/"test-indices.raw").read_bytes()
assert hashlib.sha256(rle).hexdigest()=="2c50fb02269358b0d4f4a66f3199c6b618ab3d40448b664fa95492c51aea7671"
assert hashlib.sha256(mask).hexdigest()=="a575808d2c28e3573c8993d7c780067f650a7848d4a5053371c03e8e4f8255fe"
assert len(mask)==520*120 and set(mask)=={0,1}
decoded=bytearray(); pos=0
for _ in range(120):
    row=bytearray()
    while len(row)<520:
        assert pos+2<=len(rle)
        row.extend(bytes([rle[pos+1]])*((rle[pos]&127)+1))
        pos+=2
    assert len(row)==520
    decoded.extend(row)
assert pos==len(rle) and bytes(decoded)==mask
rawtable=bytes(u.mem_read(0xA06A2B68,45*100))
u.mem_write(table,rawtable)
copyrec=table+0x2c*100
oldoptions=rd(usb+0x5c)
u.mem_write(opts,bytes(u.mem_read(oldoptions,3*12))+struct.pack("<3I",0xF1000001,0,0))
w(copyrec+0x54,4)
w(copyrec+0x5c,opts)
bitmap=g["bitmap"]
assert bitmap[:2]==b"\x81\x08" and struct.unpack_from("<HH",bitmap,2)==(520,120)
assert struct.unpack_from("<I",bitmap,8)[0]==0
u.mem_write(testhdr,bitmap[:12]+struct.pack("<I",testhdr+16)+rle)
assert bytes(u.mem_read(testhdr+16,len(rle)))==rle
assert testhdr+16+len(rle)<scratch+0x10000
local_binding={(0x2c,0x25f):testhdr}  # proposed, not installed into stock owner
print("private USB4 record",hex(copyrec),"local bitmap",hex(local_binding[(0x2c,0x25f)]),
      "RLE length",len(rle),"bounds and decode PASS")

# Construct the stock fourth graphical slot in the active RAM compositor;
# do not enlarge USB's record or assign an unproven global bitmap ID.
rc=x.call(0xA0200350,1,0x25F,ctx)
print("fourth graphical slot stock construct rc",hex(rc))
assert rc==0
rectangle=g["scratch"]+0x750
u.reg_write(UC_ARM_REG_R3,0)
rc=x.call(0xA0202524,2,0x25F,rectangle)
xywh=struct.unpack("<4I",bytes(u.mem_read(rectangle,16)))
print("fourth graphical slot stock geometry",hex(rc),xywh)
assert rc==0 and xywh==(120,360,520,120)
assert bytes(u.mem_read(usb,100))==stock_usb
assert bytes(u.mem_read(auto,100))==stock_auto
print("PASS private USB4 data + stock fourth slot; USB4 table/bitmap bridge/ACK/CONNECT not yet linked")
