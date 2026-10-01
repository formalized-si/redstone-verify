import sys, json, subprocess, itertools, random, os
import sa
def parse(txt):
    layers=[];cur=None
    for l in txt.split('\n'):
        if l.startswith('layer'): cur=[];layers.append(cur)
        elif l.strip() and not l.startswith(('name','%')): cur.append(l.split())
    return layers
def render(L): return "name: t\n"+"".join("layer\n"+"\n".join(" ".join(r) for r in ly)+"\n" for ly in L)
def cost(L): return sum(sa.blocks(ly) for ly in L)
def check(L,path):
    open(path,'w').write(render(L))
    p=subprocess.run([sa.R,'graph',path],capture_output=True,text=True)
    if p.returncode: return None
    try: return sa.evalg(json.loads(p.stdout))
    except Exception: return None
if __name__=='__main__':
    L=parse(open('cur.rsl').read()); print(cost(L))
    toks=['.','w','#','t','tN','tS','tE','tW']+[f'{k}{d}' for k in 'cs' for d in 'NSEW']+[f'r{n}{d}' for n in (1,2) for d in 'NSEW']
    base=cost(L); best=[]
    cells=[(z,i,j) for z in range(2) for i in range(5) for j in range(5) if L[z][i][j] not in sa.IO]
    for (z,i,j) in cells:
        for t in toks:
            if t==L[z][i][j]: continue
            M=[[r[:] for r in ly] for ly in L]; M[z][i][j]=t
            if cost(M)>base: continue
            if check(M,'/tmp/ms1.rsl')==0: print('OK',cost(M),z,i,j,t,flush=True)
