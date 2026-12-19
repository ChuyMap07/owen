"""El segundo servicio del IGN se usa sin cambiar el contenido ni descartar datos previos."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from owen.core import countries as C
from owen.tools import country_tools as tools

box = [-76.5, -12, -76, -11.5]
urls = []


def remote(url):
    urls.append(url)
    if "FeatureServer" in url:
        return b'{"error":{"message":"sin respuesta"}}'
    return b'{"type":"FeatureCollection","features":[]}'


for theme in ("localidades", "construcciones", "vegetacion"):
    src = C.COUNTRIES["pe"]["themes"][theme][0]
    assert C.fetch_layer(src, box, opener=remote)["features"] == []
    assert urls[-2].replace("/FeatureServer/", "/MapServer/") == urls[-1]
assert len(urls) == 6
assert C._peru_mirror(C.COUNTRIES["pe"]["themes"]["curvas"][0]) is None
assert C._peru_mirror(C.COUNTRIES["co"]["themes"]["rios"][0]) is None

with TemporaryDirectory() as root:
    folder = Path(C.sheet_folder(root, "pe", "24-k"))
    folder.mkdir(parents=True)
    path = folder / (folder.name + ".gpkg")
    path.write_bytes(b"anterior")
    (folder / "owen_hoja.json").write_text(json.dumps({"themes": {"localidades": 8},
                                                      "layers": {"localidades_a": "localidades"}}))
    sheet = {"code": "24-k", "bbox": box}
    with patch.object(C, "find_sheet", return_value=sheet), patch.object(tools, "_drop_theme") as drop, \
            patch.object(C, "fetch_layer", side_effect=C.CountryError("tiempo agotado")):
        result = tools.download_sheet("pe", "24-k", root, ["localidades"])
        assert not drop.called and path.read_bytes() == b"anterior"
        assert result["failed"] and result["themes"]["localidades"] == 8
print("11 / 11")
