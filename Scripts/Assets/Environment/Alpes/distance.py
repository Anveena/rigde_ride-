"""Build distant B01 crown meshes after review.py -- B01."""

from shutil import copyfile
from math import pi, sin, cos
from mesh import Part, export, WORK
from forest import spruce

root = WORK/'B01'/'V01'
copyfile(root/'Review'/'Race'/'Silhouette.png', root/'Textures'/'Crown_BaseColor.png')
spruce(1)
for lod in (2,3):
    card=Part('B01','Crown',True,True)
    parts=[]
    if lod==2:
        wood=Part('A01','Bark')
        wood.tube([(0,0,z) for z in [-65,0,650,900,1260]], [18,18,18,11,1], 8, wood, 4.4)
        parts.append(wood)
    for i in range(5 if lod==2 else 2):
        a=i*pi/(5 if lod==2 else 2)
        rows=[]
        for z in ([70,115,185,260,360,490,630,770,910,1050,1170,1265] if lod==2 else [-65,1265]):
            row=[]
            width = min(244,68+(1265-z)*.19) if lod==2 else 245
            for s in ([-1,0,1] if lod==2 else [-1,1]):
                x=width*s
                bend=abs(x)*.22*sin(i+z*.015) if lod==2 else 0
                row.append(([cos(a)*x-sin(a)*bend,sin(a)*x+cos(a)*bend,z],
                            (.5+x/700,(1300-z)/1400)))
            rows.append(row)
        card.grid(rows)
    export('B01','Race',lod,parts+[card],dict(Base=[0]*3,Top=[0,0,1260]))
