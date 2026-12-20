from owen.core.map_pair import frame, caption, ToolError

x, y, x1, y1 = frame([(100, 50, 110, 75), (0, 10, 10, 30)])
assert x < 0 and y < 10 and x1 > 110 and y1 > 75
assert abs((x1-x)/(y1-y) - 194/161) < 1e-8
assert caption("  Regiones  ", 15) == "Regiones"
for v in ("", "[% 2+2 %]", "A\nB", "A"*16):
    try:
        caption(v, 15)
        raise AssertionError
    except ToolError:
        pass
print("7 / 7")
