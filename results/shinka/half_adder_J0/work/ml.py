import sys, json, random, math, subprocess, os
import sa
R=sa.R
TOK=['.','.','.','.','w','w','w','#','#','t','tN','tS','tE','tW']+[f'{k}{d}' for k in 'cs' for d in 'NSEW']+[f'r{n}{d}' for n in '1' for d in 'NSEW']
IO=['L:a','L:b','O:s','O:c']
def render(g):
    s="name: m\n"
    for L in g:
        s+="layer\n"+"\n".join(" ".join(r) for r in L)+"\n"
    return s
def parse(t):
    layers=[];cur=None
    for l in t.split('\n'):
        if l.startswith('layer'): cur=[];layers.append(cur)
        elif l.strip() and not l.startswith(('name','%')): cur.append(l.split())
    return layers
def est(g):
    n=0
    for z,L in enumerate(g):
        for r in L:
            for t in r:
                if t=='.': continue
                n+=1
                if z==0 and t!='#' and not t.startswith('O:'): n+=1
    return n
def energy(g,path):
    open(path,'w').write(render(g))
    p=subprocess.run([R,'graph',path],capture_output=True,text=True)
    if p.returncode: return 1e9,None
    try: G=json.loads(p.stdout)
    except: return 1e9,None
    w=sa.evalg(G)
    if w is None: return 1e9,None
    b=est(g)
    if w==0:
        p=subprocess.run([R,'build',path,path+'.schem'],capture_output=True,text=True)
        if p.returncode: return 1e9,None
        p=subprocess.run([R,'stats',path],capture_output=True,text=True)
        b=json.loads(p.stdout)['blocks']
    return w*15+b,w
def mutate(g):
    g=[[r[:] for r in L] for L in g]
    Z=len(g);H=len(g[0]);W=len(g[0][0])
    n=random.choice([1,1,1,2])
    for _ in range(n):
        r=random.random()
        z,i,j=random.randrange(Z),random.randrange(H),random.randrange(W)
        if r<0.2:
            z2,k,l=random.randrange(Z),random.randrange(H),random.randrange(W)
            g[z][i][j],g[z2][k][l]=g[z2][k][l],g[z][i][j]
        elif r<0.3:
            # shift a token to neighbor
            di,dj=random.choice([(0,1),(1,0),(0,-1),(-1,0)])
            k,l=i+di,j+dj
            if 0<=k<H and 0<=l<W and g[z][k][l]=='.':
                g[z][k][l]=g[z][i][j];g[z][i][j]='.'
        else:
            if g[z][i][j] in IO: continue
            g[z][i][j]=random.choice(TOK)
    return g
if __name__=='__main__':
    seed=int(sys.argv[1]);iters=int(sys.argv[2]);start=sys.argv[3];T0=float(sys.argv[4])
    random.seed(seed)
    path=f'/tmp/ml_{seed}.rsl'
    g=parse(open(start).read())
    if len(sys.argv)>5:  # pad layers
        zl=int(sys.argv[5])
        while len(g)<zl: g.append([['.']*len(g[0][0]) for _ in g[0]])
    e,w=energy(g,path);print('start',e,w,flush=True)
    best=(e,g) if w==0 else (1e9,None)
    for it in range(iters):
        T=T0*(1-it/iters)+0.2
        ng=mutate(g);ne,nw=energy(ng,path)
        if ne<=e or random.random()<math.exp((e-ne)/T):
            g,e,w=ng,ne,nw
            if w==0 and e<best[0]:
                best=(e,g);print('BEST',e,flush=True)
                open(f'/tmp/ml_best_{seed}.rsl','w').write(render(g))
    print('FINAL',best[0])
