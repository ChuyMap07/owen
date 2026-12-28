"""Landsat 5 de temporada seca 1985-1995 a 50 m: mediana de hasta 2 escenas por pasada, sin nubes."""
import sys,os,warnings;warnings.filterwarnings('ignore')
from lbase import *;from scipy import ndimage as nd;from concurrent.futures import ProcessPoolExecutor
D=json.load(open('grids.json'))
def one(k):
    if os.path.exists(f'rs/{k}_ls.npz'):return k,'ya'
    try:
        d=D[k];b=d['box'];e=d['e'];R=50;bb_=(b[0],b[1],b[2],b[3]);X,Y=d['c'];got=[];S=[]
        for p,r in wrs(Y,X,4):
            L=[s for s in scenes('LT05',p,r,1985,1995) if int(s.split('_')[3][4:6]) in(1,2,3,4,5,6,11,12)]
            def f(s):
                try:return float((m:=mtl(s))['CLOUD_COVER']),s,m
                except Exception:return 99,s,None
            with ThreadPoolExecutor(12) as ex:C=sorted(ex.map(f,L),key=lambda t:t[0])
            n=0
            for c,s,m in C:
                if c>10 or n>=2:break
                q=read(s,'B4',e,bb_,500)
                if (q>0).mean()<.25:break
                with ThreadPoolExecutor(7) as ex:B_=list(ex.map(lambda t:read(s,t,e,bb_,R,Resampling.nearest if t=='BQA' else Resampling.average),['B1','B2','B3','B4','B5','B7','BQA']))
                a=np.stack([refl(B_[i],m,q_) for i,q_ in enumerate((1,2,3,4,5,7))]);u=B_[6];bad=((u>>4)&1).astype(bool)|(((u>>7)&3)==3);bad=nd.binary_dilation(bad,iterations=3)
                for i in range(6):a[i]-=np.nanpercentile(a[i],.05)*(.9 if i<4 else .5)
                a[:,bad]=np.nan;S.append(a);n+=1;got.append(s)
            if len(S)>=2 and np.isfinite(np.stack(S)[:,0]).any(0).mean()>.97:break
        A=np.nanmedian(np.stack(S),0).astype('f4');np.savez(f'rs/{k}_ls.npz',A=A,esc=got);return k,round(float(np.isfinite(A[0]).mean()),2),got
    except Exception as x:return k,'ERR '+repr(x)[:160]
if __name__=='__main__':
    with ProcessPoolExecutor(8) as ex:
        for r in ex.map(one,D):print(*r,flush=True)
