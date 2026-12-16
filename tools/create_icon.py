#!/usr/bin/env python3
"""Convert a supplied portrait artwork into the square multi-resolution installer ICO.
This only crops/resizes the supplied image, never generates or redraws its artwork.
"""
from pathlib import Path
import argparse
from PIL import Image, ImageOps

def convert(source:Path, target:Path):
    img=ImageOps.exif_transpose(Image.open(source)).convert("RGBA")
    width,height=img.size
    edge=min(width,height)
    # Keep the top title and portrait together, cropping the excess lower area.
    x=(width-edge)//2
    img=img.crop((x,0,x+edge,edge))
    img=img.resize((256,256),Image.Resampling.LANCZOS)
    img.save(target,format="ICO",sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
    print("Created icon",target, "sizes",sorted(Image.open(target).ico.sizes()))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    convert(a.image,a.output)
