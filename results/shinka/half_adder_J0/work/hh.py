import sys, sa
sa.IO_N=[]
def test(txt, f):
    rows=[l.split() for l in txt.strip().split('\n') if l.strip() and not l.startswith(('name','layer','%'))]
    G=sa.graph(rows,'/tmp/_hh_j0.rsl')
    if not G: print('graph FAIL'); return
    # evaluate custom: use generic evaluator on output 'y'
    import itertools
    nodes={n['id']:n for n in G['nodes']}
    names={n['name']:n['id'] for n in G['nodes'] if n['name']}
    res={}
    for a in (0,1):
      for b in (0,1):
        val={}
        def out(i):
            if i in val: return val[i]
            n=nodes[i]; t=n['type']
            def deliver(side):
                m=0
                for e in n['inputs']:
                    if e['side']==side: m=max(m,out(e['src'])-e['ss'])
                return max(m,0)
            if t=='lever': v=15*(a if n['name']=='a' else b)
            elif t=='torch': v=0 if max(deliver(False),deliver(True))>0 else 15
            elif t=='repeater': v=15 if deliver(False)>0 else 0
            elif t=='comparator':
                back=deliver(False); side=deliver(True)
                v=max(back-side,0) if n['params']['mode']=='subtract' else (back if back>=side else 0)
            elif t=='lamp': v=15 if deliver(False)>0 else 0
            else: v=0
            val[i]=v; return v
        res[(a,b)]=tuple(int(out(names[o])>0) for o in sorted(k for k in names if k not in('a','b')))
    print(res)
if __name__=='__main__':
    test(open(sys.argv[1]).read(),None)
