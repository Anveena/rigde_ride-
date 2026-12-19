"""Build only the two distant canopy files, using the near mesh's spray layout."""
import numpy as np
from woodland import Part, UP, conifer, hardwood, branch, foliage, save


class CrownLayout(Part):
    def __init__(self):
        super().__init__('K01','layout')
        self.sprays = []

    def grid(self,rows,close=False,flip=False):
        if not close:
            self.sprays.append(rows)

    def cap(self,*args):
        pass


def broad_spray(part,rows,spread,stretch,steps,drop=0.,attach=None):
    first = (rows[0][0][0]+rows[0][1][0])*.5
    tip = (rows[-1][0][0]+rows[-1][1][0])*.5
    wing = (rows[-1][1][0]-rows[-1][0][0])*.5
    tile = int(rows[0][0][1][0]>.6875)+2*int(rows[0][0][1][1]>.5)
    mid = np.mean([row[0][0]+row[1][0] for row in rows],axis=0)*.5
    root = first if attach is None else attach
    foliage(part,root,first+(tip-first)*stretch-UP*drop,wing*spread,
            1.6*(mid-.5*(first+tip)),tile=tile,cuts=steps,twist=UP*8)


def fir(part,r):
    layout = CrownLayout()
    conifer(layout,r)
    path = [UP*z for z in (-55,71,401,824,1386,1891)]
    path[-2] += [18,-24,0]
    path[-1] += [28,-36,0]
    branch(part,path,[29,19,15,13,9,1],5)
    k = 0
    for j in range(77):
        # Retain the same height, orientation and seed as the corresponding
        # near branch, but one angled spray replaces both hanging side shoots.
        if j%4!=2:
            broad_spray(part,layout.sprays[k],2.38,1.,2)
            broad_spray(part,layout.sprays[k+1+j%2],3.36,1.1,1,15)
        k += 5 if j%2==0 else 3
    assert k==len(layout.sprays) and len(part.tris)==398


def broadleaf(part,r):
    layout = CrownLayout()
    hardwood(layout,r)
    fork = np.array([7.,3.,401.])
    branch(part,[UP*-55,UP*48,fork],[30,19,15],7)
    for j,(dx,dy,z) in enumerate([(99,-61,1155),(-164,56,1054),(8,219,863),(186,110,794),(-38,-201,874)]):
        end = np.array([dx,dy,z])
        branch(part,[fork,.52*fork+.48*end,end],[11,6,1.2],4)
        for k in range(6):
            first = (j*6+k)*9
            root = fork+(end-fork)*(.247+.115*k)
            for idx in (0,1,6,7):
                broad_spray(part,layout.sprays[first+idx],2.37,1.085,1,attach=root)
    for i in range(7):
        broad_spray(part,layout.sprays[270+i*2],2.19,1.,1,attach=fork)
    for i in range(0,28,2):
        broad_spray(part,layout.sprays[284+i],1.88,1.,1)
    assert len(layout.sprays)==312 and len(part.tris)==397


if __name__=='__main__':
    save('K01',1,fir,far=True)
    save('K02',2,broadleaf,far=True)
