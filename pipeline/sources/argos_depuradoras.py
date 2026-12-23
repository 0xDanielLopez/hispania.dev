"""Which municipalities each public waste water treatment plant of the Comunitat Valenciana serves (ARGOS, municipal data bank of the Generalitat, with data of EPSAR).

One page per comarca with a table of three columns: name of the plant, municipality where it stands and municipalities it serves. The builder (pipeline/build/depuradoras_municipios.py) joins them with the plants of
`miterd_edar` by the name and the municipality: ARGOS has no codes of the Directive.

Reuse: ARGOS shows no conditions, only "© Copyright 2022, Generalitat". Ley 1/2022 of the Comunitat Valenciana (article 41.4) and Decreto 105/2017 (articles 61 and 63) let anyone reuse what the Generalitat
publishes, free and without a licence, citing the source and its date and without suggesting that it backs the reuse. It is not CC BY. Only the relation is taken, never the pages of epsar.gva.es, whose notice is stricter.
"""

from __future__ import annotations

import html
import re
from datetime import date

from ..core.source import Source, SourceInfo

PAGE = "https://argos.gva.es/bdmun/pls/argos_mun/DMEDB_COMADATOSDEPURADORAS.DibujaPagina?aNComaId={n}&aVLengua=c"
COMARCAS = [n for n in range(1, 35) if n != 14]  # there is no 14
MIN_PLANTS = 500  # 509 on 23-12-2026


def towns(text: str) -> list:
    """'Riba-roja de Túria, Pobla de Vallbona, la, Eliana, l'' -> ['Riba-roja de Túria', 'Pobla de Vallbona, la', "Eliana, l'"]: an article after a comma belongs to the name before it."""
    out: list[str] = []
    for part in (p.strip() for p in text.split(",")):
        if out and re.fullmatch(r"l'|el|la|els|les|los|las", part, re.I):
            out[-1] += ", " + part
        elif part:
            out.append(part)
    return out


def parse(text: str) -> tuple[int, list]:
    """Year of the table and [name, municipality where it stands, [municipalities served]] per plant."""
    year = re.search(r"Estaciones depuradoras de aguas residuales (\d{4})", text)
    cell = lambda c: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
    rows = [[cell(c) for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", r)] for r in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", text)]
    if not year or ["Nombre", "Se ubica", "Da servicio"] not in rows:
        raise ValueError("argos_depuradoras: the page has no year or no table of plants")
    # the popup of each plant is a table inside the table: its rows have one or two cells
    return int(year[1]), [[r[0], r[1], towns(r[2])] for r in rows if len(r) == 3 and r[0] != "Nombre" and "Imprimir" not in r[0]]


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


class ArgosDepuradoras(Source):
    info = SourceInfo(
        id="argos_depuradoras",
        title="ARGOS: municipios a los que da servicio cada depuradora de la Comunitat Valenciana",
        publisher="Generalitat Valenciana (portal ARGOS), con datos de EPSAR, Entitat Pública de Sanejament d'Aigües Residuals",
        homepage=PAGE.format(n=32),
        license="Reutilización libre y gratuita citando la fuente y la fecha (Ley 1/2022 de la Comunitat Valenciana, art. 41.4, y Decreto 105/2017, art. 61 y 63); no es CC BY. "
        "La Generalitat y EPSAR no participan en esta web ni la respaldan",
        description="Depuradoras públicas de la Comunitat Valenciana por comarca: nombre, municipio donde está y municipios a los que da servicio.",
        used_for=["Ficha del municipio (Servicios y cuentas): qué depuradoras sirven a los municipios valencianos (depuradoras_municipios.json)"],
    )

    def fetch(self, force=False):
        for n in COMARCAS:
            self.download(PAGE.format(n=n), f"comarca_{n:02d}.html", force=force)

    def process(self):
        items, years = {}, set()
        for n in COMARCAS:
            year, rows = parse(decode((self.raw_dir / f"comarca_{n:02d}.html").read_bytes()))
            years.add(year)
            for r in rows:
                if items.setdefault((r[0], r[1]), r) != r:
                    raise ValueError(f"argos_depuradoras: two different rows for {r[:2]}")
        if len(years) != 1 or len(items) < MIN_PLANTS:
            raise ValueError(f"argos_depuradoras: years {sorted(years)} and {len(items)} plants")
        day = date.fromtimestamp((self.raw_dir / f"comarca_{COMARCAS[0]:02d}.html").stat().st_mtime).isoformat()
        print(f"    {len(items)} plants of {len(COMARCAS)} comarcas, {sum(len(r[2]) > 1 for r in items.values())} serve several municipalities")
        return {"vintage": f"Datos de {max(years)}, consultados el {day}", "_files": [f"comarca_{n:02d}.html" for n in COMARCAS], "date": day, "year": max(years), "items": [items[k] for k in sorted(items)]}
