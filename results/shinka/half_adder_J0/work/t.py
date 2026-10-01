import sys, sa
def test(txt):
    open('/tmp/_t_j0.rsl','w').write(txt)
    import subprocess, json
    p=subprocess.run([sa.R,'graph','/tmp/_t_j0.rsl'],capture_output=True,text=True)
    if p.returncode: print('FAIL',p.stderr[:300],p.stdout[:300]); return
    G=json.loads(p.stdout)
    print('wrong',sa.evalg(G))
    toks=[t for l in txt.split('\n') if l.strip() and not l.startswith(('name','layer','%')) for t in l.split()]
    n=0
    for t in toks:
        pass
test(open(sys.argv[1]).read())
