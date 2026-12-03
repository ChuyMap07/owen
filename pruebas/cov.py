import sys, json
import os as _o, sys as _s; _d=_o.path.dirname(_o.path.abspath(__file__)); _s.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import B, Q, CTX
from owen.providers.rules import parse_intent
from owen.core import help_kb
hit=miss=0
for i,t,exp in B:
    r=parse_intent(t,CTX)
    if r[0] is None: miss+=1; print("MODEL", i, t)
    else:
        hit+=1; print("RULE ", i, str(r)[:150])
print("reglas",hit,"modelo",miss)
for q in Q: print("Q", bool(help_kb.curated_answer(q)), q)
