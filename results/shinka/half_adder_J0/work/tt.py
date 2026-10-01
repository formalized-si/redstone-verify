import sys, json, subprocess, sa
txt=open(sys.argv[1]).read()
p=subprocess.run([sa.R,'graph',sys.argv[1]],capture_output=True,text=True)
if p.returncode: print('FAIL',p.stderr[:400]); sys.exit()
print('wrong',sa.evalg(json.loads(p.stdout)))
