#!/usr/bin/env python3
"""Regenerate the exact v1.3 data-only delta from a matching, privately owned game copy.
Never writes to the game directory; original assets are not distributed in this repo.
"""
from pathlib import Path
import argparse, csv, hashlib, json, struct

ROOT = Path(__file__).resolve().parents[1]
RELEASE = json.loads((ROOT / "patch/release-manifest.json").read_text())

def sha(b):
    return hashlib.sha256(b).hexdigest().upper()

def pad(b, alignment):
    return b + b"\0" * (-len(b) % alignment)

def packstr(b):
    return pad(struct.pack("<I", len(b)) + b, 4)

def get_obj(b, objs, path):
    obj = next(o for o in objs if o["path"] == path)
    return b[obj["start"]:obj["start"] + obj["sz"]]

def text_asset(b, objs, name, path):
    original = get_obj(b, objs, path)
    name_len, = struct.unpack_from("<I", original)
    assert original[4:4+name_len] == name.encode("utf-8"), name
    at = (4 + name_len + 3) & ~3
    size, = struct.unpack_from("<I", original, at)
    source = original[at+4:at+4+size]
    assert original == packstr(name.encode("utf-8")) + packstr(source), name
    with (ROOT / "translations" / (name+".tsv")).open(encoding="utf-8", newline="") as f:
        translated = list(csv.DictReader(f, delimiter="\t"))
    lines = source.split(b"\n")
    assert len(lines) == len(translated)+1, name
    result = [lines[0]]
    for line, row in zip(lines[1:], translated):
        fields = line.split(b"\t")
        assert fields[0].decode("utf-8") == row["string_key_id"]
        fields[2] = row["Arabic_TMP_visual"].encode("utf-8")
        result.append(b"\t".join(fields))
    return packstr(name.encode("utf-8")) + packstr(b"\n".join(result))

def validate_original(b, entry, objs):
    assert len(b) == entry["originalSize"] and sha(b) == entry["originalSha256"], (
        f"{entry['file']} does not match the supported original game version")
    offset, = struct.unpack_from(">Q", b, 32)
    assert struct.unpack_from(">Q", b, 24)[0] == len(b)
    for o in objs:
        relative, size = struct.unpack_from("<qI", b, o["meta"])
        assert relative + offset == o["start"] and size == o["sz"]
    return offset

def replacement_blobs(b, objs, replacements, entry):
    """Recalculate object offsets, align changed objects, and check release operation hashes."""
    data_offset = validate_original(b, entry, objs)
    by = sorted(objs, key=lambda o:o["start"])
    indexed = {o["path"]:i for i,o in enumerate(by)}
    ops = []
    for path, data in replacements.items():
        i = indexed[path]
        o = by[i]
        old_length = (o["sz"]+7)&~7
        assert o["start"]+old_length <= (by[i+1]["start"] if i+1<len(by) else len(b))
        assert b[o["start"]+o["sz"]:o["start"]+old_length] == b"\0"*(old_length-o["sz"])
        ops.append((o["start"], old_length, pad(data,8), path, len(data)))
    ops.sort()
    delta = 0
    meta = bytearray(b[:data_offset])
    by_path = {x[3]:x for x in ops}
    for o in by:
        struct.pack_into("<q", meta, o["meta"], o["start"]+delta-data_offset)
        if o["path"] in by_path:
            op = by_path[o["path"]]
            struct.pack_into("<I", meta, o["meta"]+8, op[4])
            delta += len(op[2])-op[1]
    struct.pack_into(">Q", meta, 24, len(b)+delta)
    changes = [(0,data_offset,bytes(meta),"metadata",data_offset)] + ops
    assert len(changes) == len(entry["operations"])
    for (pos,old,new,path,_), expected in zip(changes,entry["operations"]):
        assert pos == expected["offset"] and old == expected["oldLength"]
        assert len(new) == expected["newLength"] and sha(new) == expected["sha256"], (entry["file"],path)
    assert len(b)+delta == entry["patchedSize"]
    return changes

# Byte matching algorithm used for the released installer. Commands encode copy
# from original file offset, or append literal bytes. No executable payload.
def diff(src,dst,base):
    step=8; keylen=16
    ix={}
    for i in range(0,len(src)-keylen+1,step):
        k=src[i:i+keylen]
        a=ix.setdefault(k,[])
        if len(a)<12:a.append(i)
    ins=bytearray(); pos=0; cmds=[]
    def flush():
        if ins: cmds.append(('add',bytes(ins))); ins.clear()
    while pos<len(dst):
        best,besti=0,0
        if pos+keylen<=len(dst):
            for i in ix.get(dst[pos:pos+keylen],()):
                n=keylen; limit=min(len(src)-i,len(dst)-pos)
                while n+128<=limit and src[i+n:i+n+128]==dst[pos+n:pos+n+128]: n+=128
                while n<limit and src[i+n]==dst[pos+n]:n+=1
                if n>best:best,besti=n,i
        if best>=24:
            # Reclaim pending literal prefix if it lies immediately before this match.
            back=0
            while back<len(ins) and back<besti and ins[-1-back]==src[besti-1-back]:back+=1
            if back:
                del ins[-back:]
            flush(); cmds.append(('copy',base+besti-back,best+back));pos+=best
        else:
            ins.append(dst[pos]);pos+=1
    flush()
    return cmds

def stream_delta(original, changes, entry):
    commands=[];pos=0
    for offset,old,new,_,_ in changes:
        if offset>pos:commands.append(("copy",pos,offset-pos))
        commands.extend(diff(original[offset:offset+old],new,offset))
        pos=offset+old
    if pos<len(original):commands.append(("copy",pos,len(original)-pos))
    merged=[]
    for cmd in commands:
        if merged and cmd[0]==merged[-1][0]=="copy" and merged[-1][1]+merged[-1][2]==cmd[1]:
            prior=merged.pop();merged.append(("copy",prior[1],prior[2]+cmd[2]))
        elif merged and cmd[0]==merged[-1][0]=="add":
            merged[-1]=("add",merged[-1][1]+cmd[1])
        else:merged.append(cmd)
    output=bytearray();target_hash=hashlib.sha256();target_len=literal=0
    for cmd in merged:
        if cmd[0]=="copy":
            offset,size=cmd[1:]
            output+=struct.pack("<BII",1,offset,size)
            target_hash.update(memoryview(original)[offset:offset+size])
            target_len+=size
        else:
            value=cmd[1]
            output+=struct.pack("<BI",2,len(value))+value
            target_hash.update(value)
            target_len+=len(value);literal+=len(value)
    output.append(0)
    assert target_len==entry["patchedSize"] and target_hash.hexdigest().upper()==entry["patchedSha256"]
    assert len(output)==entry["deltaLength"]
    print(f'{entry["file"]}: {len(merged)} commands; {literal} literal bytes; target SHA-256 matches')
    return output

def game_folder(p):
    if (p/"resources.assets").is_file():return p
    if (p/"Wicked Seed_Data"/"resources.assets").is_file():return p/"Wicked Seed_Data"
    raise FileNotFoundError("Specify your original Wicked Seed_Data folder")

def generate(folder):
    result=bytearray()
    for entry in RELEASE["files"]:
        original=(folder/entry["file"]).read_bytes()
        layout_name="resources-layout.json" if entry["file"]=="resources.assets" else "sharedassets0-layout.json"
        objs=json.loads((ROOT/"patch"/layout_name).read_text())
        validate_original(original,entry,objs)
        if entry["file"]=="resources.assets":
            patches={i:text_asset(original,objs,name,i) for name,i in [
                ("combat",139),("ui",141),("bestiary",142),("items",143),("challenges",147),("dialogue",148)]}
            settings=get_obj(original,objs,1447)
            patches[1447]=settings[:0x98]+struct.pack("<Iiq",1,2,5469)+settings[0x9c:]
        else:
            font=(ROOT/"third_party/DejaVuSans.ttf").read_bytes()
            assert sha(font).lower()==RELEASE["fontSha256"]
            old=get_obj(original,objs,2154)
            size,=struct.unpack_from("<I",old,2212)
            font_end=2216+((size+3)&~3)
            new_font=old[:2212]+packstr(font)+old[font_end:]
            fallback=bytearray(get_obj(original,objs,5469))
            assert fallback[0x11c:0x120]==b"\0"*4
            fallback[0x11c:0x120]=struct.pack("<I",1)
            patches={2154:new_font,5469:bytes(fallback)}
        changes=replacement_blobs(original,objs,patches,entry)
        assert len(result)==entry["deltaOffset"]
        result+=stream_delta(original,changes,entry)
        del original,changes,patches
    assert len(result)==RELEASE["deltaSize"]
    assert sha(result).lower()==RELEASE["deltaSha256"]
    assert result==(ROOT/"installer/delta.bin").read_bytes()
    print("Exact v1.3 delta verified:",sha(result).lower())
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("game_data",type=Path)
    p.add_argument("--output",type=Path,help="Optionally write regenerated delta to a NEW file outside the game directory")
    args=p.parse_args()
    folder=game_folder(args.game_data.resolve())
    data=generate(folder)
    if args.output:
        out=args.output.resolve()
        assert folder!=out and folder not in out.parents, "Do not write into the game directory"
        with out.open("xb") as f:f.write(data)
        print("Wrote",out)
