"""Which places each urban agglomeration of Andalucía groups for the treatment of its waste water (Junta de Andalucía, Orden de 6 de agosto de 2026, annex I).

One PDF of the BOJA with a table of ~2,700 rows: code and name of the agglomeration, code (INE, 11 digits) and name of the settlement, municipality and province. The codes of the agglomerations are those of
the questionnaire of Directive 91/271/EEC, so they join with the plants of `miterd_edar`. Article 3.2.b of the order: the settlements that share an agglomeration are the ones "cubiertos por infraestructuras
comunes destinadas a la depuración" in the last report to the Commission; a settlement outside it is an agglomeration of its own, with a plant or without.

`process` keeps per agglomeration the settlements of each municipality. The table is read by the position of the words (`pdftotext -tsv`): in the plain text the cells of several lines get mixed.
"""

from __future__ import annotations

import csv
import re
import shutil
import subprocess

from ..core.source import Source, SourceInfo

PAGE = "https://www.juntadeandalucia.es/boja/2026/155/2"
PDF_URL = "https://www.juntadeandalucia.es/boja/2026/155/BOJA26-155-00091-10972-01_00342202.pdf"
PDF, DATE = "orden_2026-08-06.pdf", "2026-08-12"  # the day it was published
PROVINCES = {"04", "11", "14", "18", "21", "23", "29", "41"}
CODE = re.compile(r"ES\d{12,15}")
# Left edges of the columns, in points: name of the agglomeration, code of the settlement, its name, its municipality. A word belongs to the column of its centre.
COLUMNS = (150, 240, 300, 388, 470)


def parse(tsv: str) -> list:
    """[agglomeration code, its name, code of the settlement, its name] per row of the table, from `pdftotext -tsv`."""
    pages: dict[int, list] = {}
    for w in csv.DictReader(tsv.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE):
        if w["level"] == "5":
            pages.setdefault(int(w["page_num"]), []).append((float(w["top"]), float(w["left"]), float(w["width"]), w["text"]))
    rows = []
    for _, words in sorted(pages.items()):
        codes = sorted(w for w in words if CODE.fullmatch(w[3]) and w[1] < COLUMNS[0])
        for k, (top, _, _, code) in enumerate(codes):
            end = codes[k + 1][0] - 3 if k + 1 < len(codes) else top + 45
            band = sorted((w for w in words if top - 3 <= w[0] < end), key=lambda w: (round(w[0]), w[1]))
            name, place, town = (" ".join(w[3] for w in band if a <= w[1] + w[2] / 2 < b) for a, b in zip(COLUMNS, COLUMNS[1:4]))
            if not re.fullmatch(r"\d{10,11}", place) or place.zfill(11)[:2] not in PROVINCES or not name or not town:
                raise ValueError(f"boja_aglomeraciones: cannot read the row {[code, name, place, town]}")
            rows.append([code, name, place.zfill(11), town])  # Almería: some codes come without their first zero
    return rows


def group(rows: list) -> list:
    """[code, name, {INE code of the municipality: [settlements]}], by code."""
    out: dict[str, list] = {}
    for code, name, place, town in rows:
        towns = out.setdefault(code, [code, name, {}])[2].setdefault(place[:5], [])
        if town not in towns:
            towns.append(town)
    return [out[c] for c in sorted(out)]


class BojaAglomeraciones(Source):
    info = SourceInfo(
        id="boja_aglomeraciones",
        title="Junta de Andalucía: aglomeraciones urbanas para el tratamiento de las aguas residuales (Orden de 6 de agosto de 2026, anexo I)",
        publisher="Junta de Andalucía, Consejería de Agricultura, Pesca, Agua y Desarrollo Rural (Boletín Oficial de la Junta de Andalucía)",
        homepage=PAGE,
        license="Creative Commons Reconocimiento 3.0 (aviso legal del Portal de la Junta de Andalucía): «Información obtenida del Portal de la Junta de Andalucía»",
        description="Núcleos de población y municipios que comparten depuración en cada aglomeración urbana de Andalucía, con el código de la Directiva 91/271/CEE.",
        used_for=["Ficha del municipio (Servicios y cuentas): qué depuradoras sirven a los municipios andaluces (depuradoras_municipios.json)"],
    )

    def fetch(self, force=False):
        self.download(PDF_URL, PDF, force=force, expect_binary=True)

    def process(self):
        if not shutil.which("pdftotext"):
            raise RuntimeError("pdftotext (poppler-utils) is required")
        rows = parse(subprocess.run(["pdftotext", "-tsv", str(self.raw_dir / PDF), "-"], capture_output=True, text=True, check=True).stdout)
        items = group(rows)
        towns = {c for i in items for c in i[2]}
        if len(rows) < 2700 or len(towns) < 780:
            raise ValueError(f"boja_aglomeraciones: only {len(rows)} rows and {len(towns)} municipalities")
        print(f"    {len(rows)} rows, {len(items)} agglomerations, {len(towns)} municipalities, {sum(len(i[2]) > 1 for i in items)} of several")
        return {"vintage": "Orden de 6 de agosto de 2026 (BOJA 155, de 12 de agosto)", "_files": [PDF], "date": DATE, "items": items}
