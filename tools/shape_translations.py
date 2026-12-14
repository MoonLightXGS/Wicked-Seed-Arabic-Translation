#!/usr/bin/env python3
"""Verify or export the visual RTL/TMP rendering form from editable Arabic text.
Uses FriBidi, Pillow, and fontTools. The release builder uses the checked-in
visual values; shaping dependencies are only necessary when editing/localizing.
"""
import argparse, csv, re, ctypes, collections
from pathlib import Path
from fontTools.ttLib import TTFont
from PIL import ImageFont
ROOT=Path(__file__).resolve().parents[1]
lib=ctypes.CDLL('libfribidi.so.0')
lib.fribidi_log2vis.argtypes=[ctypes.POINTER(ctypes.c_uint32),ctypes.c_int,ctypes.POINTER(ctypes.c_uint32),ctypes.POINTER(ctypes.c_uint32),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
lib.fribidi_log2vis.restype=ctypes.c_uint8
font_path=ROOT/'third_party/DejaVuSans.ttf'
font=TTFont(font_path)
cmap=font.getBestCmap()
# Preserve ASCII puzzle strings, arrows, percent signs, button placeholders,
# grade S+, and logical formats before the visual-order transformation.
protected=re.compile(
 r'\[\{\d+(?:[^{}]*)\}\]|[+-]?\{\d+(?:[^{}]*)\}(?:%)?'
 r'|(?:[0-9]+-+[0-9-]+|-[0-9]+(?:-+[0-9]+)+-?|[0-9]+---)' # puzzle fragments incl. leading/trailing hyphens
 r'|[+-]?\d+(?:[.,:/]\d+)*(?:%|\+)?'
 r'|(?<![A-Za-z])S\+|(?<![A-Za-z])REJUV|(?<![A-Za-z])QR|:[DOP)]|[←→]'
)
def shape_line(s):
 if not re.search('[\u0600-\u06ff]',s): return s
 s=re.sub('[\u064b-\u0652\u0670]','',s)
 if not s:return s
 keys={}
 def protect(m):
  token='QqX'+str(len(keys)).zfill(3)+'XqQ'
  keys[token]=m.group(0);return token
 p=protected.sub(protect,s)
 n=len(p)
 a=(ctypes.c_uint32*n)(*map(ord,p));v=(ctypes.c_uint32*n)();dr=ctypes.c_uint32(0x111)
 if not lib.fribidi_log2vis(a,n,ctypes.byref(dr),v,None,None,None):raise RuntimeError(p)
 z=''.join(map(chr,v)).replace('\ufeff','')
 for key,value in keys.items():
  assert z.count(key)==1,(key,z,s)
  z=z.replace(key,value)
 return z
# TMP doesn't wrap visual-order Arabic paragraphs in logical reading order.
# Break only long text blocks at word boundaries; leave tested UI and short
# captions alone. Pixel budget (em) is a conservative estimate, not in-game QA.
ff=ImageFont.truetype(str(font_path),48,layout_engine=ImageFont.Layout.BASIC)
def wrap_shape(s, limit=None):
 parts=re.split(r'(<br\s*/?>)',s,flags=re.I)
 for i,part in enumerate(parts):
  if not part or part.lower().startswith('<br'):continue
  if limit is None or ff.getlength(shape_line(part))<=limit*48:
   parts[i]=shape_line(part);continue
  # Reflow only at existing spaces; no words deleted. Keep protected values
  # as a phrase whenever they form an unbroken token in the source.
  words=part.split(' ')
  logical=[]; current=''
  for word in words:
   candidate=current+' '+word if current else word
   if current and word and ff.getlength(shape_line(candidate))>limit*48:
    logical.append(current.rstrip());current=word
   else:current=candidate
  if current:logical.append(current)
  parts[i]='<br>'.join(shape_line(x) for x in logical)
 return ''.join(parts)
def token_counts(s):return collections.Counter(re.findall(r'\{\d+[^{}]*\}',s))
def tags(s):return re.findall(r'<[^>]+>',s)
def numeric(s):return collections.Counter(re.findall(r'(?<![A-Za-z])\d+(?:[,.:/-]\d+)*',s))
def wrap_budget(name,key,arabic):
 if name=='ui' or len(arabic)<72:return None
 if name=='dialogue':
  if key.startswith('note_') and ('_text_' in key):return 32
  if key.startswith('text_'):return 49
 if name=='items':return 33
 if name=='bestiary':return 34
 if name=='combat' and ('_desc' in key or '_message' in key):return 38
 if name=='challenges' and '_desc' in key:return 36
 return None

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,help="Export regenerated TSVs to a NEW directory; otherwise verify the checked-in visual text")
    a=parser.parse_args()
    if a.output_dir:a.output_dir.mkdir(parents=True,exist_ok=False)
    count=0
    for f in sorted((ROOT/"translations").glob("*.tsv")):
        with f.open(encoding="utf-8",newline="") as stream:
            rows=list(csv.DictReader(stream,delimiter="\t"))
        for row in rows:
            text=row["Arabic"]
            visual=wrap_shape(text,wrap_budget(f.stem,row["string_key_id"],text))
            assert token_counts(text)==token_counts(visual)
            assert numeric(text)==numeric(visual)
            assert not {c for c in visual if ord(c)>127 and ord(c) not in cmap}
            if not a.output_dir:
                assert visual==row["Arabic_TMP_visual"],(f.name,row["string_key_id"])
            row["Arabic_TMP_visual"]=visual
            count+=1
        if a.output_dir:
            with (a.output_dir/f.name).open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["string_key_id","Arabic","Arabic_TMP_visual"],delimiter="\t",lineterminator="\n")
                writer.writeheader();writer.writerows(rows)
    print(count,"records verified/exported")

if __name__=="__main__":
    main()
