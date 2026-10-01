import sys, sa, subprocess, json
def blocks(txt):
    n=0; layer=0
    for l in txt.split('\n'):
        l=l.strip()
        if not l or l.startswith(('name','%')): continue
        if l=='layer': layer+=1; continue
        for t in l.split():
            if t=='.': continue
            n+=1
            if layer==1 and (t[0] in 'wtrcs' or t.startswith('L')): n+=1
    return n
def test(txt):
    open('/tmp/_t_j0.rsl','w').write(txt)
    p=subprocess.run([sa.R,'graph','/tmp/_t_j0.rsl'],capture_output=True,text=True)
    if p.returncode: return 'FAIL '+p.stderr[:200]
    G=json.loads(p.stdout)
    return 'wrong=%s blocks=%d'%(sa.evalg(G),blocks(txt))
if __name__=='__main__':
    for chunk in open(sys.argv[1]).read().split('====\n'):
        print(chunk.split('\n')[0], test(chunk))
