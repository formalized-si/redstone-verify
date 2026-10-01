import sys,sa
G=sa.graph_file if False else None
import json,subprocess
p=subprocess.run([sa.R,'graph',sys.argv[1]],capture_output=True,text=True)
print(p.stderr[:500])
G=json.loads(p.stdout)
print('wrong',sa.evalg(G))
