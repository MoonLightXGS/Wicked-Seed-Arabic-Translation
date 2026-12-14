#!/usr/bin/env python3
"""Reproduce the original installer version/manifest resource input data."""
from pathlib import Path
import struct
ROOT=Path(__file__).resolve().parents[1]
RSRC=0x410000
pack=lambda fmt,*a:struct.pack('<'+fmt,*a)
def align(n,a):return (n+a-1)//a*a
def pad(b,a):b.extend(b'\0'*(align(len(b),a)-len(b)))
manifest=b'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
 <assemblyIdentity version="1.0.0.0" processorArchitecture="amd64" name="WickedSeed.Arabic.Setup" type="win32"/>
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
fixed=pack('13I',0xFEEF04BD,0x10000,0x10000,0,0x10000,0,0x3f,0,0x40004,1,0,0,0)
st=ver('040904B0',children=[txt('FileDescription','Wicked Seed Arabic Translation Setup'),txt('ProductName','Wicked Seed Arabic Translation (Unofficial)'),txt('FileVersion','1.0.0.0'),txt('ProductVersion','1.0.0.0'),txt('OriginalFilename','Wicked_Seed_Arabic_Setup.exe'),txt('LegalCopyright','Unofficial fan translation; game belongs to its respective owners.')],typ=1)
version=ver('VS_VERSION_INFO',fixed,[ver('StringFileInfo',children=[st],typ=1),ver('VarFileInfo',children=[ver('Translation',pack('HH',0x409,1200))],typ=1)])
# Root -> resource type -> id 1 -> language en-US -> data.
res=bytearray(16+8*2+2*(24+24+16))
def directory(off,entries):
    res[off:off+16]=pack('IIHHHH',0,0,0,0,0,len(entries))
    for i,(key,val) in enumerate(entries):res[off+16+8*i:off+24+8*i]=pack('II',key,val)
directory(0,[(16,0x80000000|32),(24,0x80000000|96)])
for off,payload in ((32,version),(96,manifest)):
    directory(off,[(1,0x80000000|(off+24))]);directory(off+24,[(0x409,off+48)])
    pad(res,4);p=RSRC+len(res)
    res[off+48:off+64]=pack('IIII',p,len(payload),0,0)
    res.extend(payload)

expected=(ROOT/'installer/resource_input.bin').read_bytes()
assert res==expected,"Windows resource input mismatches"
print("Version/manifest resource input reproduced exactly:",len(res),"bytes")
