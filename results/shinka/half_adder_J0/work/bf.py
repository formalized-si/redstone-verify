import itertools, sys
H,W=int(sys.argv[1]),int(sys.argv[2]); NC=int(sys.argv[3])
D={'N':(0,-1),'S':(0,1),'E':(1,0),'W':(-1,0)}
cells=[(x,z) for z in range(H) for x in range(W)]
def ins(p,d):
    dx,dz=D[d]; back=(p[0]-dx,p[1]-dz)
    s1=(p[0]+dz,p[1]+dx); s2=(p[0]-dz,p[1]-dx)
    return back,(s1,s2)
opts=[(c,m,d) for c in cells for m in 'cs' for d in 'NSEW']
found=0
for comps in itertools.combinations(opts,NC):
    pos=[c[0] for c in comps]
    if len(set(pos))<NC: continue
    outs={}
    for c in comps:
        dx,dz=D[c[2]]; outs.setdefault((c[0][0]+dx,c[0][1]+dz),[]).append(c)
    inputs=set()
    for c in comps:
        b,ss=ins(c[0],c[2]); inputs.add(b); inputs.update(ss)
    inputs-=set(pos)
    lever_c=[q for q in inputs if 0<=q[0]<W and 0<=q[1]<H]
    lamp_c=[q for q in outs if q not in pos and 0<=q[0]<W and 0<=q[1]<H]
    if len(lever_c)<2 or len(lamp_c)<2: continue
    cm={c[0]:c for c in comps}
    for la,lb in itertools.permutations(lever_c,2):
        for ls,lc in itertools.permutations(lamp_c,2):
            if len({la,lb,ls,lc})<4: continue
            if ls in (la,lb) or lc in (la,lb): continue
            ok=True
            for a in (0,1):
                for b in (0,1):
                    memo={}
                    def val(q,seen=()):
                        if q==la: return 15*a
                        if q==lb: return 15*b
                        if q in cm: return comp(q,seen)
                        return 0
                    def comp(p,seen):
                        if p in memo: return memo[p]
                        if p in seen: raise RecursionError
                        _,m,d=cm[p]; bk,(s1,s2)=ins(p,d)
                        def inp(q):
                            if q in cm:
                                _,_,d2=cm[q]; dx,dz=D[d2]
                                if (q[0]+dx,q[1]+dz)!=p: return 0
                            return val(q,seen+(p,))
                        bv=inp(bk); sv=max(inp(s1),inp(s2))
                        v=max(bv-sv,0) if m=='s' else (bv if bv>=sv else 0)
                        memo[p]=v; return v
                    def lamp(r):
                        return max([comp(c[0],()) for c in outs.get(r,[])]+[0])>0
                    try:
                        if lamp(ls)!=bool(a^b) or lamp(lc)!=bool(a&b): ok=False;break
                    except RecursionError: ok=False;break
                if not ok: break
            if ok:
                found+=1
                g=[['.']*W for _ in range(H)]
                for c in comps: g[c[0][1]][c[0][0]]=c[1]+c[2]
                g[la[1]][la[0]]='L:a';g[lb[1]][lb[0]]='L:b';g[ls[1]][ls[0]]='O:s';g[lc[1]][lc[0]]='O:c'
                print('name: bf\nlayer\n'+'\n'.join(' '.join(r) for r in g)+'\n====',flush=True)
print('found',found,file=sys.stderr)
