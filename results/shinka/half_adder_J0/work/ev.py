import sys
sys.argv=[sys.argv[0]]+sys.argv[1:]
import sa
txt=open(sys.argv[1]).read().split('\n')
rows=[l.split() for l in txt if l.strip() and not l.startswith(('name','layer','%'))]
g=rows
G=sa.graph(g,'<scratch>')
print('graph ok' if G else 'graph FAIL', 'wrong bits:', sa.evalg(G) if G else None, 'est blocks', sa.blocks(g))
