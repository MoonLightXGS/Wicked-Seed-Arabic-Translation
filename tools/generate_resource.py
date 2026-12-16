#!/usr/bin/env python3
"""Reproduce the installer icon group, version info and application manifest."""
from pathlib import Path
import struct
ROOT=Path(__file__).resolve().parents[1]
RSRC=0x410000
pack=lambda fmt,*a:struct.pack('<'+fmt,*a)
def align(n,a):return (n+a-1)//a*a
def pad(b,a):b.extend(b'\0'*(align(len(b),a)-len(b)))
manifest=b'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
 <assemblyIdentity version="1.3.0.0" processorArchitecture="amd64" name="WickedSeed.Arabic.Setup" type="win32"/>
 <description>Wicked Seed unofficial Arabic translation installer</description>
 <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
 <dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="amd64" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency>
 <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
</assembly>'''
# Resource version data (standard VS_VERSION_INFO structure).
def ver(key,value=b'',children=(),typ=0,vlen=None):
    b=bytearray(pack('HHH',0,(len(value)//2 if typ else len(value)) if vlen is None else vlen,typ)+key.encode('utf-16le')+b'\0\0')
    pad(b,4);b.extend(value)
    for child in children:pad(b,4);b.extend(child)
    b[:2]=pack('H',len(b));return bytes(b)
def txt(k,v):return ver(k,(v+'\0').encode('utf-16le'),typ=1)
fixed=pack('13I',0xFEEF04BD,0x10000,0x10003,0,0x10003,0,0x3f,0,0x40004,1,0,0,0)
st=ver('040904B0',children=[txt('FileDescription','Wicked Seed Arabic Translation Setup'),txt('ProductName','Wicked Seed Arabic Translation (Unofficial)'),txt('FileVersion','1.3.0.0'),txt('ProductVersion','1.3.0.0'),txt('OriginalFilename','Wicked_Seed_Arabic_Setup_v1.3.exe'),txt('LegalCopyright','Unofficial fan translation; game belongs to its respective owners.')],typ=1)
version=ver('VS_VERSION_INFO',fixed,[ver('StringFileInfo',children=[st],typ=1),ver('VarFileInfo',children=[ver('Translation',pack('HH',0x409,1200))],typ=1)])

# Windows ICO directory entries supply the raw icon images and the group
# resource's metadata. The group uses resource IDs instead of ICO offsets.
ico=(ROOT/'installer/setup_icon.ico').read_bytes()
reserved,kind,count=struct.unpack_from('<HHH',ico,0)
assert reserved==0 and kind==1 and count==7
icons={}
group=bytearray(pack('HHH',0,1,count))
for i in range(count):
    pos=6+16*i
    w,h,colors,reserved,planes,bpp,n,at=struct.unpack_from('<BBBBHHII',ico,pos)
    assert reserved==0 and at+n<=len(ico)
    rid=i+1
    icons[rid]={0x409:ico[at:at+n]}
    group.extend(pack('BBBBHHIH',w,h,colors,reserved,planes,bpp,n,rid))
tree={3:icons,14:{101:{0x409:bytes(group)}},16:{1:{0x409:version}},24:{1:{0x409:manifest}}}
# Resource tree: type -> ID -> language -> IMAGE_RESOURCE_DATA_ENTRY.
res=bytearray()
def allocate(n):
    pad(res,4);a=len(res);res.extend(b'\0'*n);return a
def directory(branch):
    pos=allocate(16+8*len(branch))
    res[pos:pos+16]=pack('IIHHHH',0,0,0,0,0,len(branch))
    for i,(key,value) in enumerate(sorted(branch.items())):
        if isinstance(value,dict):
            child=0x80000000|directory(value)
        else:
            child=allocate(16)
            payload=allocate(len(value))
            res[payload:payload+len(value)]=value
            res[child:child+16]=pack('IIII',RSRC+payload,len(value),0,0)
        res[pos+16+8*i:pos+24+8*i]=pack('II',key,child)
    return pos
assert directory(tree)==0
output=ROOT/'installer/resource_input.bin'
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true',help='Regenerate the checked-in resource input')
    a=p.parse_args()
    if a.write:output.write_bytes(res)
    else:assert output.read_bytes()==res,"Windows resource input mismatches"
    print("Icon, version and manifest resource input reproduced exactly:",len(res),"bytes")
