import json, random, subprocess, sys, os, math, tempfile
R="<repo>/rsv/target/release/rsv"
TOK=['.','.','.','w','w','w','#','t','tN','tS','tE','tW']+[f'{k}{d}' for k in 'cs' for d in 'NSEW']*2+[f'r1{d}' for d in 'NSEW']
IO=['L:a','L:b','O:s','O:c']
def render(g): return "name: t\nlayer\n"+"\n".join(" ".join(r) for r in g)+"\n"
def graph(g,path):
    open(path,'w').write(render(g))
    p=subprocess.run([R,'graph',path],capture_output=True,text=True)
    if p.returncode!=0: return None
    try: return json.loads(p.stdout)
    except: return None
def evalg(G):
    nodes={n['id']:n for n in G['nodes']}
    names={n['name']:n['id'] for n in G['nodes'] if n['name']}
    if not all(k in names for k in IO_N): return None
    wrong=0
    for a in (0,1):
        for b in (0,1):
            val={}; state={}
            def out(i):
                if i in val: return val[i]
                if state.get(i)==1: raise RecursionError
                state[i]=1
                n=nodes[i]; t=n['type']
                def deliver(side):
                    m=0
                    for e in n['inputs']:
                        if e['side']==side:
                            m=max(m,out(e['src'])-e['ss'])
                    return max(m,0)
                if t=='lever': v=15*(a if n['name']=='a' else b)
                elif t=='torch': v=0 if max(deliver(False),deliver(True))>0 else 15
                elif t=='repeater': v=15 if deliver(False)>0 else 0
                elif t=='comparator':
                    back=deliver(False); side=deliver(True)
                    if n['params']['mode']=='subtract': v=max(back-side,0)
                    else: v=back if back>=side else 0
                elif t=='lamp': v=15 if deliver(False)>0 else 0
                elif t=='wire': v=0
                else: raise ValueError(t)
                state[i]=2; val[i]=v; return v
            try:
                s=out(names['s'])>0; c=out(names['c'])>0
            except RecursionError: return None
            except ValueError: return None
            wrong+= (s!=(a^b)) + (c!=(a&b))
    return wrong
IO_N=['a','b','s','c']
def blocks(g):
    n=0
    for r in g:
        for t in r:
            if t=='.': continue
            n+=1
            if t[0] in 'wtrcs' or t.startswith('L'): n+=1
    return n
def energy(g,path):
    G=graph(g,path)
    if G is None: return 1e9,None
    w=evalg(G)
    if w is None: return 1e9,None
    return w*20+blocks(g), w
def init(H,W):
    g=[['.']*W for _ in range(H)]
    cells=[(i,j) for i in range(H) for j in range(W)]
    for t,c in zip(IO,random.sample(cells,4)): g[c[0]][c[1]]=t
    return g
def mutate(g):
    H,W=len(g),len(g[0]); g=[r[:] for r in g]
    r=random.random()
    i,j=random.randrange(H),random.randrange(W)
    if r<0.12:
        # swap two cells
        k,l=random.randrange(H),random.randrange(W)
        g[i][j],g[k][l]=g[k][l],g[i][j]
    elif r<0.17:
        # shift row/col? skip: move IO
        pass
    else:
        if g[i][j] in IO:
            return g
        g[i][j]=random.choice(TOK)
    return g
def run(H,W,seed,iters,T0=6.0):
    random.seed(seed)
    path=f"<scratch>"
    g=init(H,W); e,w=energy(g,path)
    best=None
    for it in range(iters):
        T=T0*(1-it/iters)+0.3
        ng=mutate(g); ne,nw=energy(ng,path)
        if ne<=e or random.random()<math.exp((e-ne)/T):
            g,e,w=ng,ne,nw
            if w==0 and (best is None or e<best[0]):
                best=(e,[r[:] for r in g]); print(H,W,seed,'BEST',e,flush=True); print(render(g),flush=True)
    return best
if __name__=='__main__':
    H,W,seed,iters=map(int,sys.argv[1:5])
    b=run(H,W,seed,iters)
    print('FINAL',b and b[0])
