import numpy as np
from owen.core.ndvi_series import timeline, regression, ToolError

days = ["2024-03-01", "2024-02-29", "2024-01-01"]
keys = ["C", "B", "A"]
assert [k for _, k in timeline(keys, days)] == ["A", "B", "C"]
for ids, dates in [(keys, days[:2]), (keys, days[:2]+days[:1]), (keys, days[:2]+["2023-02-29"]),
                   (["C", "B", "B"], days), (keys, days[:2]+["20240501"])]:
    try:
        timeline(ids, dates)
        raise AssertionError
    except ToolError:
        pass
x = np.array([0, 14, 730])
cube = np.array([[[.1+d*.0005, .4-d*.0001, 0, .1, .4]] for d in x])
cube[1, 0, 3:] = [np.nan, 1.2]
slope, sums, n = regression(cube, x)
assert n == 3 and np.isnan(slope[0,3:]).all()
assert np.allclose(slope[0,:3], [.18262125, -.03652425, 0])
assert np.allclose(sums, .5+x*.0004)
print("9 / 9")
