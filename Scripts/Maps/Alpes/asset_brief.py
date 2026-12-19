"""Export the TRL3/4 scene anchors in UE centimetres for environment artists."""
import csv
import hashlib
import math
import struct
import zlib
from pathlib import Path

game=Path(__file__).resolve().parents[3]
folder=game/"Assets"/"Maps"/"Alpes"/"Placement"
folder.mkdir(exist_ok=True,parents=True)
names=['','Tape','Crate','Rock','Boulder','Log','Stump','RootBall','Root','Ice','IceFin','Fence']
tasks=['','D01','D04','C03','C04','A01','A03','A02','A04','C01','C02','D03']
src=game/"Saved/Maps/Alpes"/"Snow"/"Alpes.trails"
blob=src.read_bytes()
tag,base,n,total,forks,crc=struct.unpack_from("<4sIIIII",blob)
assert tag in (b'TRL3',b'TRL4') and zlib.crc32(blob[24:])==crc
assert base==struct.unpack_from('<I',src.with_name('Alpes.bin').read_bytes(),12)[0]
tiles={struct.unpack_from('<HH',blob,24+4*i):i for i in range(n)}

def elevation(x,y):
    u,v=(705600-x)/1400,(529200-y)/1400
    index=tiles[int(u),int(v)]
    i,j=(u%1)*16,(v%1)*16
    p,q=i%1,j%1
    node=289*index+int(i)+17*int(j)
    a,b,c,d=[struct.unpack_from('<i',blob,24+4*n+9*(node+k))[0] for k in (0,1,17,18)]
    return a+(b-a)*p+(c-a)*q if p+q<=1 else d+(c-d)*(1-p)+(b-d)*(1-q)

with (folder/'Placement.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    out=csv.writer(stream)
    out.writerow(['feature_id','task','kind','pair_or_tape','A_X_cm','A_Y_cm','A_groundZ_cm',
                  'B_X_cm','B_Y_cm','B_groundZ_cm','spanXY_cm','axis_yaw_deg','height_cm','contact','trail_crc32'])
    for i in range(total):
        k,x,y,a,b,h=struct.unpack_from('<6i',blob,24+n*(4+289*9)+24*i)
        pair='T%02d'%(i//8+1) if k==1 else 'L%03d'%(i+(k==7)) if k in (5,7) else ''
        assert 90<=math.hypot(a-x,b-y)<=660
        out.writerow([i,tasks[k],names[k],pair,x,y,round(elevation(x,y),2),a,b,round(elevation(a,b),2),
                      round(math.hypot(a-x,b-y),2),round(math.degrees(math.atan2(b-y,a-x)),3),
                      h,'solid' if k in (4,6,7,10,11) else 'clearance',f'{crc:08x}'])
print(tag,total,hashlib.sha256(blob).hexdigest())
