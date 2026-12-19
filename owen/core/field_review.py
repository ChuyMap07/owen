"""Comprobaciones locales para preparar un proyecto de QField, sin leer sus registros."""
from collections import Counter

_TEXT = {
    "header": ("QField · Capas revisadas %d · %.1f MiB locales detectados", "QField · %d layers · %.1f local MiB detected",
               "QField · %d camadas · %.1f MiB locais detectados", "QField · %d couches · %.1f Mio locaux détectés"),
    "empty": ("Añade una capa de captura.", "Add a survey layer.", "Adicione uma camada de coleta.",
              "Ajoutez une couche de saisie."),
    "ok": ("Sin avisos. Prueba el paquete sin red antes de salir.", "No warnings. Test the package offline first.",
           "Sem avisos. Teste o pacote offline antes de sair.", "Aucune alerte. Testez le paquet hors ligne avant de partir."),
    "absolute": ("Guarda con rutas relativas.", "Save relative paths.", "Salve com caminhos relativos.",
                 "Enregistrez les chemins relatifs."),
    "form": ("Formulario automático. Revisa los campos de captura.", "Check the default form before data collection.",
             "Revise o formulário automático antes da coleta.", "Vérifiez le formulaire automatique avant la saisie."),
    "crs": ("Comprueba el SRC ausente, local o distinto del proyecto.", "Check missing, local or differing CRS.",
            "Confira o SRC ausente, local ou diferente.", "Vérifiez le SCR absent, local ou différent."),
    "heavy": ("Más de 1 GiB. Recorta los datos al área de trabajo.", "Over 1 GiB. Clip to the survey area.",
              "Mais de 1 GiB. Recorte a área.", "Plus de 1 Gio. Découpez la zone à étudier."),
    "readonly": ("Sin edición local directa. Para capturar, exporta a GeoPackage.",
                 "No direct local editing. Export survey data to GeoPackage.",
                 "Sem edição local direta. Exporte para GeoPackage.", "Édition locale indisponible. Exportez en GeoPackage."),
    "multi": ("GeoPackage con varias capas. Separa las que no llevarás.",
              "Multiple layers in one GeoPackage. Separate unneeded layers.",
              "GeoPackage com várias camadas. Separe as desnecessárias.",
              "Plusieurs couches dans le GeoPackage. Séparez les couches inutiles."),
    "online": ("Prepara una copia local.", "Prepare an offline copy.", "Prepare uma cópia local.",
               "Préparez une copie locale."),
    "invalid": ("Repara la fuente de datos.", "Repair the data source.", "Corrija a fonte de dados.",
                "Réparez la source de données."),
}


def review(rows, project_crs, lang="es"):
    idx = {"en": 1, "pt": 2, "fr": 3}.get(lang[:2], 0)
    sizes = {r["file"]: r["size"] for r in rows if r.get("file")}
    used = Counter(r.get("file") for r in rows)
    size = sum(sizes.values())
    issues = []

    def warn(code, name=""):
        issues.append({"code": code, "layer": name})

    if not rows:
        warn("empty")
    if size > 1024**3:
        warn("heavy")
    for r in rows:
        name = r["name"]
        path = r.get("file", "")
        if not r["valid"]:
            warn("invalid", name)
            continue
        if r.get("absolute"):
            warn("absolute", name)
        if r.get("online"):
            warn("online", name)
        if not r["crs"].startswith("EPSG:") or r["crs"] != project_crs:
            warn("crs", name)
        if r.get("vector"):
            if not r.get("editable"):
                warn("readonly", name)
            elif not r.get("form"):
                warn("form", name)
        if path.lower().endswith(".gpkg") and (r.get("multi") or used[path] > 1):
            warn("multi", name)
    lines = [_TEXT["header"][idx] % (len(rows), size / 1024**2)]
    for issue in issues:
        lines.append(" • " + (issue["layer"] + " — " if issue["layer"] else "") + _TEXT[issue["code"]][idx])
    if not issues:
        lines.append(_TEXT["ok"][idx])
    return {"message": "\n".join(lines), "issues": issues, "size_bytes": size}
