import sys, random, math, time
from ms import *
def cost(L):
    n=0
    for z,ly in enumerate(L):
        for r in ly:
            for t in r:
                if t=='.': continue
                n+=1
                if z==0 and t!='#': n+=1
    return n
toks=['.','.','.','w','w','#','#','tN','tS','tE','tW','t']+[f'{k}{d}' for k in 'cs' for d in 'NSEW']+[f'r1{d}' for d in 'NSEW']
seed=int(sys.argv[1]); random.seed(seed)
L0=parse(open('cur.rsl').read())
print('base',cost(L0),check(L0,f'/tmp/ms_{seed}.rsl'))
def energy(L):
    w=check(L,f'/tmp/ms_{seed}.rsl')
    if w is None: return 1e9,None
    return 20*w+cost(L),w
cur=L0; e,_=energy(cur); best=e; T=3.0; t0=time.time()
while time.time()-t0<float(sys.argv[2]):
    M=[[r[:] for r in ly] for ly in cur]
    for _ in range(random.choice([1,1,2,3])):
        z=random.randrange(2);i=random.randrange(5);j=random.randrange(5)
        if M[z][i][j] in sa.IO: continue
        if random.random()<0.15:
            k=random.randrange(5);l=random.randrange(5)
            if M[z][k][l] not in sa.IO and M[z][i][j] not in sa.IO: M[z][i][j],M[z][k][l]=M[z][k][l],M[z][i][j]
        else: M[z][i][j]=random.choice(toks)
    e2,w=energy(M)
    if e2<=e or random.random()<math.exp((e-e2)/T):
        cur,e=M,e2
        if w==0 and e<best:
            best=e; print('BEST',e,flush=True); open(f'best_{seed}_{e}.rsl','w').write(render(cur))
    T=max(0.3,T*0.9998)
