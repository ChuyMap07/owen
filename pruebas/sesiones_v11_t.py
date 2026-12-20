from owen.core.session_pause import typed

assert typed("crs_report", {}) == {}
assert typed("slope", {"dem": "x"})["unit"] == "grados"
assert not typed("buffer_layer", {"layer": "x", "distance": 20})["dissolve"]
for tool, args in (("run_pyqgis", {}), ("preview_db_sql", {}), ("export_layout", {}),
                   ("inspect_layer", {"layer":"x", "sql":"x"}), ("reproject_layer", {"layer":"x", "crs":"1"}),
                   ("buffer_layer", {"layer":"x","distance":float("nan")}), ("slope", {"unit":"x","dem":"x"})):
    try:
        typed(tool, args)
        raise AssertionError
    except ValueError:
        pass
print("10 / 10")
