"""Which municipalities of Galicia each waste water treatment plant serves: the official register of urban agglomerations (Augas de Galicia, approved by the Xunta on 3-11-2025).

One table per province: municipality, code and name of each agglomeration it belongs to. The code is that of the questionnaire of Directive 91/271/EEC with dots (32.054.13.02.01.0 is ES12 32054 130201 0), so
the 120 Galician plants of `miterd_edar` join with it. Each agglomeration also has a form (PDF) with its settlements, their municipality and their population equivalents.

TABLE is what those forms say of the agglomerations of several municipalities with a plant in the questionnaire, read on 23-12-2026 (`pdftotext -layout`; three of them are images and were read by eye). A
municipality is in when its settlements add up to a tenth of its population or more; "(parcial)" when it is less than half. Below a tenth (49 people of Marín in Bueu, an industrial estate of Ponte Caldelas in
Os Praceres) a line on the page of the municipality would mislead. `process` checks that each pair is still in the tables. 49 municipalities are not in the register: that does not mean they have no plant.
"""

from __future__ import annotations

import html
import re

from ..core.source import Source, SourceInfo
from .pigss_aglomeraciones import rows

HOME = "https://augasdegalicia.xunta.gal/seccion-tema/c/Planificacion_do_saneamento?content=rexistro-oficial-aauu/seccion.html"
PAGES = {
    "coruna.html": HOME + "&sub=subseccion01/",
    "lugo.html": HOME + "&std=concellos-lugo.html&sub=subseccion01/",
    "ourense.html": HOME + "&std=concellos-ourense&sub=subseccion01/",
    "pontevedra.html": HOME + "&std=concellos-pontevedra&sub=subseccion01/",
}
APPROVED = "2025-11-03"
# Code of the questionnaire -> municipalities. The comment is the name of the plant.
TABLE = {
    "ES12150020801010": "15002 Ames, 15013 Brión",  # Bertamiráns
    "ES12150040212010": "15004 Ares, 15015 Cabanas (parcial), 15035 Fene, 15051 Mugardos",  # Ares-Mugardos-Fene
    "ES12150200201010": "15020 Carnota, 15034 Dumbría (parcial)",  # Carnota
    "ES12150230301010": "15023 Cee, 15028 Corcubión",  # Cee-Corcubión
    "ES12150300501010": "15030 A Coruña, 15005 Arteixo, 15017 Cambre, 15031 Culleredo, 15058 Oleiros",  # Bens
    "ES12150360001010": "15036 Ferrol, 15054 Narón",  # Ferrol-Narón
    "ES12150650505010": "15065 Padrón, 15033 Dodro (parcial)",  # Padrón
    "ES12150690701010": "15069 Pontedeume, 15015 Cabanas",  # Cabanas-Pontedeume
    "ES12150820200000": "15082 Teo, 15002 Ames (parcial)",  # Calo-Milladoiro
    "ES12320190000000": "32019 O Carballiño, 32045 Maside (parcial)",  # Carrás
    "ES12320541302011": "32054 Ourense, 32008 Barbadás, 32026 Coles",  # Ourense
    "ES12320851401010": "32085 Verín, 32050 Monterrei, 32021 Castrelo do Val",  # Verín
    "ES12360060308010": "36006 Cambados, 36061 Vilanova de Arousa",  # Cambados-Vilanova de Arousa
    "ES12360230201010": "36023 A Guarda, 36048 O Rosal",  # A Guarda
    "ES12360270403010": "36027 Meaño, 36051 Sanxenxo",  # Meaño
    "ES12360310101010": "36031 Mondariz-Balneario, 36030 Mondariz (parcial)",  # Mondariz-Balneario
    "ES12360381006011": "36038 Pontevedra, 36026 Marín, 36041 Poio, 36058 Vilaboa (parcial)",  # Os Praceres
    "ES12360460106010": "36046 Ribadumia, 36061 Vilanova de Arousa (parcial), 36027 Meaño (parcial)",  # Barrantes
    "ES12360510810010": "36051 Sanxenxo, 36041 Poio (parcial)",  # Sanxenxo
    "ES12360530101990": "36053 Soutomaior, 36058 Vilaboa (parcial)",  # Arcade
    "ES12360551201010": "36055 Tui, 36033 Mos, 36039 O Porriño, 36049 Salceda de Caselas",  # Tui
    "ES12360572700000": "36057 Vigo, 36045 Redondela (parcial)",  # Teis
}


def register(page: str) -> set:
    """{(INE code, code of the agglomeration, only digits)} of one page: the cells of the municipality span the rows of its agglomerations."""
    out, town = set(), None
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page):
        cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", row)]
        for c in cells:
            if re.fullmatch(r"\d{5}", c):
                town = c
            elif re.fullmatch(r"\d{2}\.\d{3}\.\d{2}\.\d{2}\.\d{2}\.\d", c):
                if town is None:
                    raise ValueError(f"augas_galicia: {c} comes before any municipality")
                out.add((town, c.replace(".", "")))
    return out


def missing(items: list, pairs: set) -> list:
    """The municipalities of `items` that the register no longer gives to their agglomeration. The last digit is the number of the plant in the questionnaire and 0 in the register."""
    return [f"{ine} {name} in {code}" for code, towns in items for ine, name, _ in towns if (ine, code[4:-1] + "0") not in pairs]


class AugasGalicia(Source):
    info = SourceInfo(
        id="augas_galicia",
        title="Rexistro oficial de aglomeracións urbanas de Galicia (3-11-2025)",
        publisher="Augas de Galicia (Xunta de Galicia)",
        homepage=PAGES["coruna.html"],
        license="Reutilización permitida, también comercial, citando la fuente y sin desnaturalizar el contenido (aviso legal de Augas de Galicia)",
        description="Municipios gallegos que comparten depuradora en cada aglomeración urbana, con el código de la Directiva 91/271/CEE.",
        used_for=["Ficha del municipio (Servicios y cuentas): qué depuradoras sirven a los municipios gallegos (depuradoras_municipios.json)"],
    )

    def fetch(self, force=False):
        for name, url in PAGES.items():
            self.download(url, name, force=force)

    def process(self):
        pairs = {p for name in PAGES for p in register((self.raw_dir / name).read_text(encoding="utf-8", errors="replace"))}
        items = [[code, rows(t)] for code, t in sorted(TABLE.items())]
        lost = missing(items, pairs)
        if lost or len(pairs) < 500:
            raise ValueError(f"augas_galicia: {len(pairs)} rows, and the register no longer says {lost}: read the new forms")
        print(f"    {len(pairs)} rows of the register, {len({t for t, _ in pairs})} municipalities; {len(items)} agglomerations of several with a plant")
        return {"vintage": "Registro aprobado el 3 de noviembre de 2025", "_files": list(PAGES), "date": APPROVED, "items": items}
