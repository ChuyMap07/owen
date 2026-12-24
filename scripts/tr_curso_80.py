"""Traducciones de los datos estructurales leídos del informe (2.77.0). Una línea por texto: español|inglés|portugués|francés."""
import json
import os

T = [line.split("|") for line in """\
Leo el informe escaneado %s (página %d de %d)…|Reading the scanned report %s (page %d of %d)…|Leio o relatório digitalizado %s (página %d de %d)…|Je lis le rapport numérisé %s (page %d sur %d)…
- %d de esas mediciones vienen de páginas escaneadas, leídas con OCR: compáralas con el PDF (el campo «nota» lo dice)|- %d of those measurements come from scanned pages read with OCR: compare them with the PDF (the “nota” field says so)|- %d dessas medições vêm de páginas digitalizadas, lidas com OCR: compare com o PDF (o campo «nota» avisa)|- %d de ces mesures viennent de pages numérisées lues par OCR : comparez-les avec le PDF (le champ « nota » l'indique)
- Páginas escaneadas que faltan por leer: %s. Pídeme la carta otra vez y sigo con ellas|- Scanned pages still to read: %s. Ask me for the chart again and I will continue with them|- Páginas digitalizadas que faltam ler: %s. Peça a carta de novo e continuo com elas|- Pages numérisées restant à lire : %s. Redemandez-moi la carte et je continue
- El informe tiene páginas escaneadas que no puedo leer: %s. Dime «instala el lector de texto» y pídeme la carta otra vez|- The report has scanned pages I cannot read: %s. Tell me “instala el lector de texto” (install the text reader) and ask for the chart again|- O relatório tem páginas digitalizadas que não consigo ler: %s. Diga «instala el lector de texto» (instalar o leitor de texto) e peça a carta de novo|- Le rapport contient des pages numérisées que je ne peux pas lire : %s. Dites « instala el lector de texto » (installer le lecteur de texte) et redemandez la carte
Instalo rapidocr-onnxruntime en el Python de QGIS.|I will install rapidocr-onnxruntime in QGIS's Python.|Instalo rapidocr-onnxruntime no Python do QGIS.|J'installe rapidocr-onnxruntime dans le Python de QGIS.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    known = {}
    for name in os.listdir(here):
        if name.startswith("en") and "v277_" not in name:
            with open(os.path.join(here, name), encoding="utf-8") as fh:
                known.update(json.load(fh))
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v277_informes.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T if row[0] not in known}, fh, ensure_ascii=False, indent=1, sort_keys=True)
