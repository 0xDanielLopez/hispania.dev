"""Which municipalities each public waste water treatment plant of Cataluña serves (Agència Catalana de l'Aigua, ACA).

Two layers of the same source. The open dataset k288-dig3 (Socrata) lists the public sewer systems with a plant, one row per year; it carries the code of the
urban agglomeration of Directive 91/271/EEC and a link to the sheet ("fitxa", PDF) of the system. The municipalities served are only in the sheet, in the field
"Municipis assistits": names in capitals split by " / ", each with the settlements served in brackets when it is not all of them ("(parcial)" when it does not say which).

`fetch` downloads the dataset, its metadata and the sheets of the systems of the latest year whose agglomeration code starts with ES (the others, RL..., are too small for the
questionnaire of the Directive, so no plant of the `miterd_edar` interim carries them). `process` keeps per system the code, the name and those municipalities, nothing else of the
sheet (the operating company is not kept). The names are matched to INE codes by the builder (pipeline/build/depuradoras_municipios.py).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from ..core.source import Source, SourceInfo

DATASET = "https://analisi.transparenciacatalunya.cat/d/k288-dig3"
ROWS_URL = "https://analisi.transparenciacatalunya.cat/resource/k288-dig3.json?$limit=5000"
META_URL = "https://analisi.transparenciacatalunya.cat/api/views/k288-dig3.json"
ROWS, META = "sistemas.json", "metadatos.json"


def latest(rows: list) -> list:
    """The systems of the latest year of the dataset with an agglomeration code of the Directive, sorted by the code of the system."""
    year = max(r["any"] for r in rows)
    return sorted((r for r in rows if r["any"] == year and str(r.get("codi_aglomeracio", "")).startswith("ES")), key=lambda r: r["codi_sistema"])


def sheet_name(row: dict) -> str:
    return "fitxes/" + row["fitxa"]["url"].rsplit("/", 1)[1]


def split_served(text: str) -> list:
    """'A (x; y) / B' -> [['A', 'x; y'], ['B', None]]; the slashes and brackets inside brackets do not split."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        depth += (ch == "(") - (ch == ")")
        if ch == "/" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    out = []
    for p in filter(None, (" ".join(p.split()) for p in [*parts, cur])):
        m = re.fullmatch(r"([^()]+?)(?: ?\((.*)\))?", p)
        if depth or not m:
            raise ValueError(f"gencat_depuradoras: cannot read the municipality {p!r}")
        out.append([m.group(1), m.group(2)])
    return out


def parse_sheet(text: str) -> tuple[str, list]:
    """Date (ISO) and municipalities of a sheet in `pdftotext -layout`. The label "Municipis assistits" is centred against its cell, so lines of the cell come above it too."""
    m = re.search(r"Data de generació: (\d\d)/(\d\d)/(\d\d)", text)
    cell = re.search(r"^ *Municipi EDAR .*\n([\s\S]*?)^ *Any de posada en marxa", text, re.M)
    if not m or not cell or cell.group(1).count("Municipis assistits") != 1:
        raise ValueError("gencat_depuradoras: the sheet has no date or no field 'Municipis assistits'")
    return f"20{m.group(3)}-{m.group(2)}-{m.group(1)}", split_served(cell.group(1).replace("Municipis assistits", " "))


class GencatDepuradoras(Source):
    info = SourceInfo(
        id="gencat_depuradoras",
        title="Agència Catalana de l'Aigua: municipios que sirve cada depuradora pública de Cataluña",
        publisher="Generalitat de Catalunya, Departament de Territori, Habitatge i Transició Ecològica, Agència Catalana de l'Aigua (ACA)",
        homepage=DATASET,
        license="Llicència oberta d'ús d'informació - Catalunya (el metadato del conjunto dice «See Terms of Use» y enlaza esa licencia) y condiciones generales de reutilización "
        "de gencat.cat para las fichas (Ley 37/2007): citar la fuente y la fecha de la última actualización, sin alterar ni desnaturalizar la información",
        description="Sistemas públicos de saneamiento en alta de Cataluña con depuradora: código de la aglomeración y municipios asistidos según la ficha de cada sistema.",
        used_for=["Ficha del municipio (Servicios y cuentas): qué depuradoras sirven a los municipios catalanes (depuradoras_municipios.json)"],
    )

    def fetch(self, force=False):
        self.download(META_URL, META, force=force)
        rows = latest(json.loads(self.download(ROWS_URL, ROWS, force=force).read_text(encoding="utf-8")))
        for r in rows:
            self.download(r["fitxa"]["url"], sheet_name(r), force=force, expect_binary=True)

    def process(self):
        if not shutil.which("pdftotext"):
            raise RuntimeError("pdftotext (poppler-utils) is required")
        rows = latest(json.loads((self.raw_dir / ROWS).read_text(encoding="utf-8")))
        updated = json.loads((self.raw_dir / META).read_text(encoding="utf-8"))["rowsUpdatedAt"]

        def read(r):
            path = self.raw_dir / sheet_name(r)
            try:
                return parse_sheet(subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout)
            except ValueError as e:
                raise ValueError(f"{path.name}: {e}") from None

        with ThreadPoolExecutor(4) as pool:
            sheets = list(pool.map(read, rows))
        items = [[r["codi_aglomeracio"], " ".join(r["sistema"].split()), served] for r, (_, served) in zip(rows, sheets)]
        date = max(d for d, _ in sheets)
        print(f"    {len(items)} systems of {rows[0]['any']}, sheets of {date}, {sum(len(i[2]) for i in items)} municipality entries")
        return {"vintage": f"Fichas de la Agència Catalana de l'Aigua generadas el {date}", "_files": [ROWS, META], "date": date,
                "updated": datetime.fromtimestamp(updated, timezone.utc).date().isoformat(), "year": int(rows[0]["any"]), "items": items}
