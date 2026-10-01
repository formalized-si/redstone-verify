import sys, json, subprocess, sa
for f in sys.argv[1:]:
    p=subprocess.run([sa.R,'graph',f],capture_output=True,text=True)
    if p.returncode: print(f,'FAIL',p.stderr[:200]); continue
    print(f,'wrong',sa.evalg(json.loads(p.stdout)))
