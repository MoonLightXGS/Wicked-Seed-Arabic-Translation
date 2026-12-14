"""Compile with GCC and link using GNU binutils' Windows x64 PE/COFF linker.
Convert only verified ELF PC-relative relocations to standard COFF REL32.
"""
from pathlib import Path
import struct as st, subprocess as sp, re, sys
P=Path(__file__).resolve().parent
def run(*args):return sp.check_output(args,cwd=P,text=True,stderr=sp.STDOUT)
def pack(fmt,*args):return st.pack('<'+fmt,*args)
def get(fmt,b,o=0):return st.unpack_from('<'+fmt,b,o)
def cstr(b,o):return b[o:b.index(b'\0',o)].decode()
def al(n,a):return (n+a-1)//a*a
class Coff:
    def __init__(self):self.sections=[];self.symbols=[];self.strings=bytearray()
    def longname(self,s):o=4+len(self.strings);self.strings+=s.encode()+b'\0';return o
    def section(self,name,data,size,flags,align=1):
        self.sections.append([name,bytearray(data),size,flags|((align.bit_length())<<20),[]]);return len(self.sections)
    def sym(self,name,value,sec,storage=2,typ=0):
        self.symbols.append((name,value,sec,typ,storage));return len(self.symbols)-1
    def rel(self,sec,off,symbol,kind):self.sections[sec-1][4].append((off,symbol,kind))
    def write(self,path):
        sh=bytearray();body=bytearray();offset=20+40*len(self.sections)
        for name,data,size,flags,rels in self.sections:
            namebytes=name.encode();sname=namebytes.ljust(8,b'\0') if len(namebytes)<=8 else ('/'+str(self.longname(name))).encode().ljust(8,b'\0')
            ro=offset+len(body) if data else 0
            body+=data
            rp=offset+len(body) if rels else 0
            for r in rels:body+=pack('IIH',*r)
            sh+=sname+pack('IIIIIIHHI',0,0,size,ro,rp,0,len(rels),0,flags)
        symat=offset+len(body)
        symout=bytearray()
        for name,value,sec,typ,storage in self.symbols:
            n=name.encode();symout+=(n.ljust(8,b'\0') if len(n)<=8 else pack('II',0,self.longname(name)))+pack('IhHBB',value,sec,typ,storage,0)
        path.write_bytes(pack('HHIIIHH',0x8664,len(self.sections),0,symat,len(self.symbols),0,0)+sh+body+symout+pack('I',4+len(self.strings))+self.strings)
def convert(src,dest):
    b=src.read_bytes();assert b[:5]==b'\x7fELF\x02' and b[5]==1
    shoff=get('Q',b,40)[0];shentsize,shnum,shstr=get('HHH',b,58)
    sh=[get('IIQQQQIIQQ',b,shoff+i*shentsize) for i in range(shnum)]
    shstr=sh[shstr];names=b[shstr[4]:shstr[4]+shstr[5]]
    nm=[cstr(names,x[0]) for x in sh];co=Coff();mapping={}
    for i,x in enumerate(sh):
        name=nm[i];kind=x[1];flags=x[2];off,sz=x[4:6]
        if not flags&2 or not sz:continue
        assert name in ('.text','.bss','.data') or name.startswith('.rodata'),name
        newname='.rdata' if name.startswith('.rodata') else name
        flags=(0x60000020 if name=='.text' else 0xc0000080 if name=='.bss' else 0x40000040 if newname=='.rdata' else 0xc0000040)
        mapping[i]=co.section(newname,b'' if kind==8 else b[off:off+sz],sz,flags,int(x[8] or 1))
    symtab=next(i for i,x in enumerate(sh) if x[1]==2);s=sh[symtab];strings=sh[s[6]];strings=b[strings[4]:strings[4]+strings[5]]
    symbols={}
    for i in range(s[5]//s[9]):
        o=s[4]+i*s[9];n,info,other,sec,val,size=get('IBBHQQ',b,o);kind=info&15;bind=info>>4
        if i==0 or (sec not in mapping and sec!=0):continue
        name=cstr(strings,n) if n else nm[sec]
        if kind==3:name='section_'+str(sec)
        symbols[i]=co.sym(name,val,mapping.get(sec,0),2 if bind else 3,0x20 if kind==2 else 0)
    for i,x in enumerate(sh):
        if x[1]!=4 or x[7] not in mapping:continue
        assert x[6]==symtab
        sec=mapping[x[7]]
        for off in range(x[4],x[4]+x[5],x[9]):
            r,info,a=get('QQq',b,off);sym,kind=info>>32,info&0xffffffff
            assert kind==2 and sym in symbols,(kind,sym,nm[i])
            # ELF S+A-P -> standard COFF S+A'-(P+4).
            st.pack_into('<i',co.sections[sec-1][1],r,a+4)
            co.rel(sec,r,symbols[sym],4)
    co.write(dest)
groups={
'KERNEL32.dll':'GetModuleHandleW GetModuleFileNameW GetEnvironmentVariableW GetCurrentProcessId GetTickCount GetLastError ExitProcess GetFileAttributesW CreateFileW ReadFile WriteFile GetFileSizeEx SetFilePointerEx FlushFileBuffers CloseHandle MoveFileExW DeleteFileW CreateMutexW CreateThread CreateToolhelp32Snapshot Process32FirstW Process32NextW CompareStringOrdinal',
'USER32.dll':'RegisterClassW CreateWindowExW DefWindowProcW ShowWindow UpdateWindow DestroyWindow PostQuitMessage GetMessageW TranslateMessage DispatchMessageW PostMessageW SendMessageW SetWindowTextW GetWindowTextW EnableWindow SetFocus MessageBoxW LoadCursorW LoadIconW GetSysColorBrush AdjustWindowRectEx GetSystemMetrics',
'GDI32.dll':'CreateFontW DeleteObject',
'SHELL32.dll':'SHBrowseForFolderW SHGetPathFromIDListW',
'OLE32.dll':'OleInitialize OleUninitialize CoTaskMemFree'
}
def imports():
    co=Coff()
    desc=co.section('.idata$2',b'',0,0xc0000040,4)
    ilt=co.section('.idata$4',b'',0,0xc0000040,8)
    iat=co.section('.idata$5',b'',0,0xc0000040,8)
    names=co.section('.idata$6',b'',0,0xc0000040,2)
    dlls=co.section('.idata$7',b'',0,0xc0000040,1)
    def append(sec,b,alignment=1):
        data=co.sections[sec-1][1];data.extend(b'\0'*(al(len(data),alignment)-len(data)));o=len(data);data+=b;co.sections[sec-1][2]=len(data);return o
    for dll,functions in groups.items():
        ds=append(desc,b'\0'*20)
        dllsym=co.sym('dll_'+dll,append(dlls,dll.encode()+b'\0'),dlls,3)
        list_ilt=co.sym('ilt_'+dll,len(co.sections[ilt-1][1]),ilt,3)
        list_iat=co.sym('iat_'+dll,len(co.sections[iat-1][1]),iat,3)
        for o,sym in [(0,list_ilt),(12,dllsym),(16,list_iat)]:co.rel(desc,ds+o,sym,3)
        for f in functions.split():
            hs=co.sym('hint_'+f,append(names,b'\0\0'+f.encode()+b'\0',2),names,3)
            lo=append(ilt,b'\0'*8,8);io=append(iat,b'\0'*8,8)
            co.sym(f,io,iat,2)
            co.rel(ilt,lo,hs,3);co.rel(iat,io,hs,3)
        append(ilt,b'\0'*8);append(iat,b'\0'*8)
    # Real relocation to support normal ASLR.
    d=co.section('.data',b'\0'*8,8,0xc0000040,8)
    sym=co.sym('reloc_anchor',0,d,3);co.rel(d,0,sym,1)
    co.write(P/'imports.obj')
def delta():
    co=Coff();d=(P/'delta.bin').read_bytes();sec=co.section('.rdata',d,len(d),0x40000040,16)
    co.sym('_binary_delta_bin_start',0,sec,2);co.sym('_binary_delta_bin_end',len(d),sec,2)
    co.write(P/'delta.obj')
def resources():
    # Windows resource data from earlier build; fix each data RVA through a COFF RVA relocation.
    res=bytearray((P/'resource_input.bin').read_bytes());va=0x410000
    res=res.replace('1.0.0.0'.encode('utf-16le'),'1.1.0.0'.encode('utf-16le'))
    fixed=res.find(pack('I',0xFEEF04BD))
    if fixed>=0:
        st.pack_into('<I',res,fixed+8,0x10001);st.pack_into('<I',res,fixed+16,0x10001)
    co=Coff();sec=co.section('.rsrc',res,len(res),0x40000040,4)
    def fix(o):
        nn,ni=get('HH',res,o+12)
        for i in range(nn+ni):
            v=get('I',res,o+16+i*8+4)[0]
            if v&0x80000000:fix(v&0x7fffffff)
            else:
                data=get('I',res,v)[0]-va;assert 0<=data<len(res)
                # Use a symbol at the data RVA, addend 0.
                sym=co.sym('resource_data_'+str(v),data,sec,3)
                st.pack_into('<I',co.sections[sec-1][1],v,0)
                co.rel(sec,v,sym,3)
    fix(0);co.write(P/'resources.obj')
run('gcc','-c','-mabi=ms','-fshort-wchar','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fpie','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-jump-tables','-O2','-Wall','-Wextra','setup.c','-o','setup.o')
convert(P/'setup.o',P/'setup.obj');imports();delta();resources()
print(run('ld','-m','i386pep','--subsystem','windows:6.0','--entry','entry','--image-base','0x140000000','--dynamicbase','--nxcompat','--high-entropy-va','--enable-reloc-section','--no-insert-timestamp','--disable-auto-import','-o','setup_debug.exe','setup.obj','delta.obj','imports.obj','resources.obj'))
sym=run('nm','-n','setup_debug.exe');print(sym[-1000:])
names={'execute','chosen','mode','success','result','entry'}
header=[]
for line in sym.splitlines():
    p=line.split()
    if len(p)==3 and p[2] in names:header.append(f'#define {p[2].upper()}_RVA 0x{int(p[0],16)-0x140000000:x}')
assert len(header)==len(names),header
(P/'symbols.h').write_text('\n'.join(header)+'\n')
run('objcopy','--strip-all','setup_debug.exe','../Wicked_Seed_Arabic_Setup_v1.1.exe')
print('Built standard linked executable.')

# Reproduce the public v1.1 file byte for byte. GNU objcopy writes the current
# time into the PE COFF header. Set the recorded original release timestamp
# and calculate the standard PE checksum (not a signature).
import hashlib
import json
release = json.loads((P.parent/'patch/release-manifest.json').read_text())
out = P.parent/release['installerFilename']
b = bytearray(out.read_bytes())
pe = st.unpack_from('<I',b,0x3c)[0]
assert b[pe:pe+4] == b'PE\0\0'
st.pack_into('<I',b,pe+8,release['releaseCoffTimestamp'])
checksum_offset = pe+24+64
st.pack_into('<I',b,checksum_offset,0)
checksum = 0
for word, in st.iter_unpack('<H', b + (b'\0' if len(b)%2 else b'')):
    checksum += word
    checksum = (checksum & 0xffff) + (checksum >> 16)
checksum = ((checksum & 0xffff) + (checksum >> 16)) + len(b)
st.pack_into('<I',b,checksum_offset,checksum)
out.write_bytes(b)
sha=hashlib.sha256(b).hexdigest()
print("Built SHA-256:",sha)
if sha != release['installerSha256']:
    raise RuntimeError("Build does not match the published release; use documented GCC/binutils versions.")
print("Byte-for-byte public release match.")
