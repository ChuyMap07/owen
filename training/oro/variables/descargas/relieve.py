"""Relieve de 30 m (anterior a los tajos) con 4 km de margen, en la malla de cada carta."""
import json,math,gzip,os,urllib.request,time,numpy as np,rasterio
from rasterio.warp import reproject,Resampling,transform_bounds
from concurrent.futures import ProcessPoolExecutor,ThreadPoolExecutor
G=json.load(open('grids.json'));M=4000
def bb(g):b=g['box'];return b[0]-M,b[1]-M,b[2]+M,b[3]+M
def tiles(g):
    w,s,e,n=transform_bounds(g['e'],4326,*bb(g));return[(a,o) for a in range(math.floor(s),math.floor(n)+1) for o in range(math.floor(w),math.floor(e)+1)]
def get(t):
    a,o=t;f=f'hgt/N{a:02d}W{-o:03d}.npy'
    if os.path.exists(f):return
    for i in range(4):
        try:
            z=np.frombuffer(gzip.decompress(urllib.request.urlopen(f'https://s3.amazonaws.com/elevation-tiles-prod/skadi/N{a:02d}/N{a:02d}W{-o:03d}.hgt.gz',timeout=90).read()),'>i2').astype('f4');n=int(len(z)**.5);np.save(f,z.reshape(n,n));return
        except Exception as x:err=x;time.sleep(2)
    return t,repr(err)
def one(k):
    g=G[k];b=bb(g);W,H=round((b[2]-b[0])/30),round((b[3]-b[1])/30);T=rasterio.transform.from_origin(b[0],b[3],30,30);Z=np.full((H,W),np.nan,'f4')
    for a,o in tiles(g):
        z=np.load(f'hgt/N{a:02d}W{-o:03d}.npy').copy();z[z<-500]=np.nan;q=1/(len(z)-1);t=np.full((H,W),np.nan,'f4')
        reproject(z,t,src_transform=rasterio.transform.from_origin(o-q/2,a+1+q/2,q,q),src_crs=4326,dst_transform=T,dst_crs=g['e'],resampling=Resampling.bilinear,src_nodata=np.nan,dst_nodata=np.nan);Z=np.where(np.isnan(Z),t,Z)
    np.save(f'rs/{k}_dem.npy',Z);return k,float(np.isfinite(Z).mean())
if __name__=='__main__':
    L=sorted({t for g in G.values() for t in tiles(g)});print(len(L),'mosaicos',[x for x in ThreadPoolExecutor(12).map(get,L) if x],flush=True)
    with ProcessPoolExecutor(4) as x:r=list(x.map(one,G))
    print(len(r),'cartas; con huecos',[a for a in r if a[1]<.999])
