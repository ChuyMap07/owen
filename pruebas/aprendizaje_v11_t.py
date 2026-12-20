import random
from owen.core import practice_progress as P

levels = P.read('{"scale":2,"cells":false,"ndvi":8,"other":2}')
assert levels == {"scale": 2}
assert not P.read("incorrecto")
for key in P.TOPICS:
    for level in range(4):
        q, args, answer, hint = P.exercise(key, level, random.Random(10))
        assert q % args and answer > 0 and hint
    assert P.update({key: 3}, key, True)[key] == 3
    assert P.update({key: 0}, key, False)[key] == 0
assert P.recommend(levels) == "cells"
assert P.recommend(levels, "cells") == "ndvi"
print("34 / 34")
