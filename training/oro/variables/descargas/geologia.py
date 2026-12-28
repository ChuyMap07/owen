import sys;sys.path[:0]=["/tmp/w193/training/oro","/tmp/w193"]
import json,glob,re,math,pickle,numpy as np,pyproj,ajustar as A;from osgeo import ogr;from owen.core import gold_sites as G;from owen.core.text import normalize;from scipy import ndimage as nd
from concurrent.futures import ProcessPoolExecutor
AU=re.compile(r"\bAu\b");RX=[(2,r"andesit|dacit|traquit"),(3,r"riolit|ignimbrit|riodacit"),(4,r"basalt"),(5,r"caliz|dolomi|marga"),(6,r"lutit|arenisc|limolit|conglomer|yeso"),(7,r"gneis|esquisto|cuarcit|meta|filita|pizarra|milonit|marmol|skarn")];RX=[(i,re.compile(p)) for i,p in RX]
ROC=["relleno","intrusivo","andesita","riolita","basalto","caliza","clastica","metamorfica","otra"];AGE=["antigua","mesozoica","paleo-eoceno","oligo-mioceno","plio-cuat","sin edad"]
def lit(k,d):
    if k<2:return 0
    if k==2:return 1
    n=normalize(d or "");p=[(m.start(),i) for i,r in RX for m in [r.search(n)] if m];return min(p)[1] if p else 8
def age(c):
    c=re.sub(r"\(\?\)|\?","",c or "")
    if re.match(r"p(?:T|C|K|e)|P(?!l)|C(?!g)|D(?!i)|O[A-Z]|Mp|Pe",c) or c.startswith(("pT","pC")):return 0
    if re.match(r"K?s?Tpa|KsTp|Tpa|Tp[ae]|Te(?!o)|TpT",c) :return 2
    if re.match(r"T[om]|Teo|Tq",c):return 3
    if re.match(r"Tpl|Q|TmQ",c):return 4
    if re.match(r"TR|Tr|J|K",c):return 1
    if c.startswith("T"):return 3
    return 5
def one(a):
    k,gp,T,src,sh,B,S,F=a
    ds=ogr.Open(gp);l=ds.GetLayerByName("unidades");sr=l.GetSpatialRef();e=int(sr.GetAuthorityCode(None));sr.SetAxisMappingStrategy(0);x0,x1,y0,y1=l.GetExtent();c=100
    box=[np.floor(x0/c)*c,np.floor(y0/c)*c,np.ceil(x1/c)*c,np.ceil(y1/c)*c];sp=int((box[3]-box[1])/c),int((box[2]-box[0])/c)
    R=[];K=[0];N=[0];L=[0];E=[5];H=[0];nm={}
    for i,f in enumerate(l,1):
        ky,d=f["clave"] or "",f["descripcion"] or "";R.append((f.GetGeometryRef().Clone(),i));q=G.kind(ky,d);K.append(q);N.append(nm.setdefault(ky or d,len(nm)+1));L.append(lit(q,d));E.append(age(ky));H.append(q==2 and bool(re.search(r"porfid|dique|aplit|pegmat|subvolc|cuello",normalize(d)) or re.match(r".*P[A-Z][a-z]?",ky)))
    ix=A.burn(R,box,sp,sr);K,N,L,E,H=(np.array(v)[ix] for v in(K,N,L,E,H))
    FL=[];FR=[]
    for f in ds.GetLayerByName("estructuras"):
        t=f["tipo"] or ""
        if t.startswith("falla") and "fractura" not in t and "revisar" not in(f["fuente"] or ""):FL.append((f.GetGeometryRef().Clone(),1))
    fa=A.burn(FL,box,sp,sr,True)>0 if FL else np.zeros(sp,bool);ex=lambda m,r:np.exp(-nd.distance_transform_edt(~m)*100./r).astype("f4") if m.any() else np.zeros(sp,"f4");ok=G.visible(K)
    co=G.contacts(N,K);P=G.features(K,co,A.distance(K==2),A.distance(fa));X={"Owen "+n:P[n] for n in G.FEATURES}
    X["contacto a 300 m"]=ex(co,300.);X["falla a 300 m"]=ex(fa,300.);X["falla y contacto juntos"]=np.sqrt(X["contacto a 300 m"]*X["falla a 300 m"]);X["densidad de fallas 3 km"]=np.sqrt(G.average(fa,31))
    I=K==2;lb,n=nd.label(I);s=np.bincount(lb.ravel());s[0]=0;X["intrusivo chico (<3 km2)"]=ex((s[lb]>0)&(s[lb]<300),800.);X["porfido o dique"]=ex(H>0,800.)
    ed=I&nd.binary_dilation(~I&(K==3));X["borde de intrusivo"]=ex(ed,500.);X["adentro de intrusivo grande"]=(np.minimum(nd.distance_transform_edt(I),20)/20).astype("f4")
    X["borde del relleno"]=ex(K==1,800.)
    a_=(E==2);b_=(E==3);X["base del paquete oligoceno"]=ex(nd.binary_dilation(b_)&nd.binary_dilation((E<=2)&(K>1)),500.)
    for i in range(1,8):X["roca "+ROC[i]]=nd.uniform_filter((L==i).astype("f4"),5)
    for i in range(5):X["edad "+AGE[i]]=nd.uniform_filter(((E==i)&(K>1)).astype("f4"),5)
    X["intrusivo contra caliza"]=ex(I&nd.binary_dilation(L==5),800.)
    # alteracion (misma regla estricta)
    t=None if sh else pyproj.Transformer.from_crs(src,e,always_xy=True)
    def f(x,y):
        U,V=T[0]*x+T[1]*y+T[2],T[3]*x+T[4]*y+T[5];U,V=(U+sh[0],V+sh[1]) if sh else t.transform(U,V);return np.floor((box[3]-V)/c).astype(int),np.floor((U-box[0])/c).astype(int)
    M=np.zeros(sp,bool)
    q=ogr.Open("sitios_y_alteracion.gpkg");l4=q.GetLayerByName("zonas_alteracion");l4.SetAttributeFilter("carta='%s'"%k)
    if l4.GetFeatureCount():
        from osgeo import osr
        s4=osr.SpatialReference();s4.ImportFromEPSG(4326);s4.SetAxisMappingStrategy(0);ct=osr.CoordinateTransformation(s4,sr);gz=[]
        for z in l4:
            g=z.GetGeometryRef().Clone();g.Transform(ct);gz.append((g,1))
        M=A.burn(gz,box,sp,sr)>0
    X["alteracion"]=ex(M,500.)
    si=[]
    for b in B:
        x,y=b["rot"]
        if not(F[0]<x<F[2] and F[1]<y<F[3]):continue
        r=dict(k=k,au=bool(AU.search(b["sub"])),nom=b["nom"],sub=b["sub"],tipo=b["tipo"],lab=tuple(int(v) for v in f(x,y)),sim=tuple(int(v) for v in f(*b["sim"][:2])) if b["sim"] else None,clase=b["sim"][2] if b["sim"] else None,rot=(x,y));si.append(r)
    lon,lat=pyproj.Transformer.from_crs(e,4326,always_xy=True).transform((box[0]+box[2])/2,(box[1]+box[3])/2)
    return k,dict(X={n:v.astype("f4") for n,v in X.items()},ok=ok,K=K,L=L.astype("i1"),E=E.astype("i1"),N=N,nm={v:u for u,v in nm.items()},alt=M,s=si,c=(lon,lat),box=box,e=e)
if __name__=="__main__":
    J=[];w=sys.argv[1]
    if w=="22":
        Y=pickle.load(open("sym22.pkl","rb"))
        for k in Y:
            z=np.load(f"ht/{k}.npz");src,sh,_=json.load(open(glob.glob(f"gp/*_{k}_GM.j")[0]));J.append((k,glob.glob(f"gp/*_{k}_GM.gpkg")[0],list(z["T"]),src,sh,Y[k]["B"],None,list(z["F"])))
    else:
        Y=pickle.load(open("sym2.pkl","rb"))
        for k in Y:
            j=json.load(open(f"cv/{k}.json"));J.append((k,f"cv/{k}.gpkg",j["T"],j["epsg_src"],j["shift"],Y[k]["B"],None,j["frame"]))
    with ProcessPoolExecutor(4) as x:o=dict(x.map(one,J))
    pickle.dump(o,open(f"F{w}.pkl","wb"));print(len(o),sum(sum(s["au"] for s in d["s"]) for d in o.values()))
