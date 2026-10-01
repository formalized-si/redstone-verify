import json, random, subprocess, sys, math, os
import sa
R=sa.R
TOK=['.','.','.','.','w','w','w','#','#','t','tN','tS','tE','tW']+[f'{k}{d}' for k in 'cs' for d in 'NSEW']*2+[f'r{n}{d}' for n in '1' for d in 'NSEW']
IOS=['L:a','L:b','O:s','O:c']
def parse(txt):
    L=[];cur=None
    for l in txt.split('\n'):
        if l.startswith(('name','%')) or not l.strip(): continue
        if l.strip()=='layer': cur=[];L.append(cur);continue
        cur.append(l.split())
    return L
def render(L): return "name: t\n"+"".join("layer\n"+"\n".join(" ".join(r) for r in ly)+"\n" for ly in L)
def blocks(L):
    n=0
    for k,ly in enumerate(L):
        for r in ly:
            for t in r:
                if t!='.':
                    n+=1
                    if k==0 and t!='#': n+=1
    return n
def energy(L,path):
    open(path,'w').write(render(L))
    p=subprocess.run([R,'graph',path],capture_output=True,text=True)
    if p.returncode!=0: return 1e9,None
    try: G=json.loads(p.stdout)
    except: return 1e9,None
    w=sa.evalg(G)
    if w is None: return 1e9,None
    return w*20+blocks(L),w
def mutate(L):
    L=[[r[:] for r in ly] for ly in L]
    K=len(L);H=len(L[0]);W=len(L[0][0])
    r=random.random()
    def cell(): return random.randrange(K),random.randrange(H),random.randrange(W)
    k,i,j=cell()
    if r<0.15:
        k2,i2,j2=cell(); L[k][i][j],L[k2][i2][j2]=L[k2][i2][j2],L[k][i][j]
    elif r<0.25:
        # move a random nonair cell to a neighbor (shift)
        dk,di,dj=random.choice([(0,1,0),(0,-1,0),(0,0,1),(0,0,-1),(1,0,0),(-1,0,0)])
        k2,i2,j2=k+dk,i+di,j+dj
        if 0<=k2<K and 0<=i2<H and 0<=j2<W:
            L[k][i][j],L[k2][i2][j2]=L[k2][i2][j2],L[k][i][j]
    else:
        if L[k][i][j] in IOS: return L
        L[k][i][j]=random.choice(TOK)
    return L
def run(seed,iters,path):
    random.seed(seed)
    L=parse(open('cur.rsl').read())
    # optionally pad
    e,w=energy(L,path); best=(e,L)
    for it in range(iters):
        T=1.5*(1-it/iters)+0.3
        ng=mutate(L)
        if random.random()<0.3: ng=mutate(ng)
        ne,nw=energy(ng,path)
        if ne<=e or random.random()<math.exp((e-ne)/T):
            L,e,w=ng,ne,nw
            if w==0 and e<best[0]:
                best=(e,L); print('BEST',e,flush=True); print(render(L),flush=True)
    return best
if __name__=='__main__':
    seed=int(sys.argv[1]);iters=int(sys.argv[2])
    run(seed,iters,f'/tmp/sa2_{seed}.rsl')
    print('done')
