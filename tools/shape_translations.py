#!/usr/bin/env python3
"""Verify or export the visual RTL/TMP rendering form from editable Arabic text.
Uses FriBidi, Pillow, and fontTools. The release builder uses the checked-in
visual values; shaping dependencies are only necessary when editing/localizing.
"""
import argparse, csv, re, ctypes, collections, functools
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
# Item tooltips: balance short lines to avoid one-word orphan endings, and
# prefer existing sentence boundaries. Never reorder the logical lines.
def wrap_item(s, limit=16):
    def paragraph(part):
        if ff.getlength(shape_line(part)) <= limit*48:
            return shape_line(part)
        words = part.split(' ')
        @functools.lru_cache(None)
        def best(i):
            if i == len(words):
                return (0, 0, ())
            options = []
            for j in range(i+1, len(words)+1):
                line = ' '.join(words[i:j])
                visual = shape_line(line)
                width = ff.getlength(visual)/48
                if width > limit and j > i+1:
                    break
                rest = best(j)
                # Minimize number of lines first, then balance widths and
                # discourage separating a preposition from the next phrase.
                awkward = 6 if words[j-1] in {'من','في','على','إلى','حتى','عند','مع','عن','أو','و'} else 0
                boundary = -10 if j < len(words) and words[j-1].endswith(('.', '!', '؟', '،')) else 0
                options.append((1+rest[0], (limit-width)**2+awkward+boundary+rest[1], (visual,)+rest[2]))
            return min(options)
        return '<br>'.join(best(0)[2])
    return ''.join(part if part.lower().startswith('<br') else paragraph(part)
                   for part in re.split(r'(<br\s*/?>)', s, flags=re.I))
def token_counts(s):return collections.Counter(re.findall(r'\{\d+[^{}]*\}',s))
def tags(s):return re.findall(r'<[^>]+>',s)
def numeric(s):return collections.Counter(re.findall(r'(?<![A-Za-z])\d+(?:[,.:/-]\d+)*',s))
# Different panels need different widths. These em budgets are based on
# the supplied screenshots and conservative estimates, not measured Unity
# RectTransforms. Keep the previously tested dialogue/note budgets.
def wrap_budget(name,key,arabic):
    if name == 'dialogue':
        if key.startswith('note_') and '_text_' in key: return 32
        if key.startswith('text_'): return 49
        if key.startswith('params_'): return 26
    if name == 'items':
        if key.endswith('_obtain'): return 22
        if key.endswith('_unlockdesc'): return 31
    if name == 'bestiary' and key.startswith('bestiary_'):
        return 27
    if name == 'combat':
        if key.startswith('tutorial_') and '_desc' in key: return 18
        if key.startswith('unlock_') and key.endswith('_desc'): return 25
        if key.startswith('difficulty_') and '_desc' in key: return 26
        if key.startswith('params_') and key.endswith('_message'): return 24
    if name == 'challenges':
        if key.endswith('_desc'): return 26
        if key.endswith('_unlock'): return 24
    if name == 'ui':
        if re.match(r'ui_(combatintro|dream)tutorial\d+_label$',key): return 24
        if key == 'ui_tutorials_notice': return 27
        if key in {'ui_health_desc','ui_energy_desc','ui_stamina_desc',
                   'ui_level_desc','ui_offense_desc','ui_upgrade_bat_effect'}:
            return 24
        if key.startswith('ui_randomizer') and key.endswith('_label') and len(arabic)>70: return 28
        if key.startswith('ui_ellafinal') and key.endswith('_label') and len(arabic)>65: return 28
        if key.startswith('ui_loadingtip'): return 38
        if key.endswith(('_desc','_notice','_effect')): return 31
        if key.endswith('_label') and len(arabic)>75: return 31
    return None

# Skills use a narrower panel than general combat descriptions. Keep each
# logical sentence segment short enough to avoid TMP auto-wrapping visual RTL.
# These breaks preserve the original Arabic wording exactly.
SKILL_LINES = {
    "skill_finality_desc": ["اسحق هدفك بوابل متواصل", "من الهجمات المدمرة."],
    "skill_focus_desc": ["يزيد ضرر كل هجمات السلاح اللاحقة", "في سلسلة الإجراءات."],
    "skill_improvisedflash_desc": ["اصنع قنبلة وميض وارمها بسرعة", "نحو جميع الأعداء لتسبب ضرر ترنّح كبيرًا."],
    "skill_throwstone_desc": ["التقط حجرًا وارمه على عدو واحد", "لتسبب ضرر ترنّح كبيرًا."],
    "skill_throwingknives_desc": ["ارمِ 3 سكاكين بدائية الصنع على العدو", "لإلحاق ضرر هجومي.", "مكافأة ضرر هائلة ضد الأعداء المترنّحين."],
    "skill_vengeance_desc": ["ألْغِ ضرر الهجوم التالي وأعد الضرر إلى العدو", "إذا كان الهجوم قريب المدى."],
}

def render_text(name,key,text):
    if name=="combat" and key.startswith("skill_") and key.endswith("_desc"):
        parts=SKILL_LINES.get(key,[text])
        assert " ".join(parts)==text, ("update skill line breaks",key)
        visual=[shape_line(part) for part in parts]
        assert all(ff.getlength(part)<=20*48 for part in visual), ("skill line too wide",key)
        return "<br>".join(visual)
    # Item tooltips can be narrower than the skill panel. Always wrap in
    # logical order first, even for short strings (e.g. the empty coffee cup).
    # Include item effects and costume descriptions, but preserve the separate
    # large weapon-unlock paragraphs and acquisition screens.
    if name == "items" and (key.endswith("_desc") or key in
                            {"effect_vagabond2", "effect_lastword2", "effect_soldier2"}):
        return wrap_item(text, 16)
    budget=wrap_budget(name,key,text)
    if budget is not None:
        # Dialogue and notes already passed player testing. Preserve their
        # known wrapping unless the old length shortcut left an overwide line.
        if name == 'dialogue':
            return wrap_shape(text,budget)
        result=wrap_item(text,budget)
        if name=='combat' and key.startswith('tutorial_') and '_desc' in key:
            max_lines=3 if key=='tutorial_tutorialtime_desc0' else 2
            assert result.count('<br>')+1 <= max_lines, (key,'too many tutorial lines')
        return result
    return wrap_shape(text,None)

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
            visual=render_text(f.stem,row["string_key_id"],text)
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
