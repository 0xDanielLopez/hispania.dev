"""How the page writes the names of the treatment plants. The questionnaire has nearly all of them in capitals and without accents ("GUARENA - OLIVA DE MERIDA - CRISTINA").

In order: a name already written by hand for the town page (depuradoras_municipios.NAMES, SHARED_NAMES, REST_NAMES), WRITTEN, the name of its municipality when it is the same word by word, the sheet of its
system in Cataluña, and else a rule: words in lower case with their capital, and the accents that the same word has in the names of the municipalities (of its province first)."""

from __future__ import annotations

import json
import re
from collections import Counter

from ..core.store import WEB_DATA, load_interim_payload
from .depuradoras_municipios import NAMES, REST_NAMES, SHARED_NAMES, article_first, fold, join_key, owner, served_by

LOWER = {"de", "del", "dels", "la", "las", "el", "els", "los", "les", "y", "i", "e", "en", "do", "da", "dos", "das", "des", "sa", "ses", "es", "a", "o", "al", "d", "l"}
# What the rule does not write well (read one by one on 23-12-2026).
WRITTEN = {
    "CARRAS (O CARBALLIÑO)": "Carrás (O Carballiño)", "COMARCAL BREÑAS_MAZO": "Breñas-Mazo",
    "VALLE DEL VINALOPO": "Valle del Vinalopó", "SISTEMA CALLOSA DEL SEGURA": "Callosa de Segura", "CREVILLENTE - DERRAMADOR_URBANA": "Crevillente-Derramador Urbana",
    "CREVILLENTE - DERRAMADOR_INDUSTRIAL": "Crevillente-Derramador Industrial", "LLIBER - JALON": "Llíber-Xaló", "ROJALES - LO PEPIN": "Rojales-Lo Pepín", "ORIHUELA - COSTA": "Orihuela Costa",
    "ALACANTI NORTE": "Alacantí Norte", "POBLETS - VERGER": "Els Poblets-El Verger", "ALCORA": "L'Alcora", "COVES DE VINROMA": "Les Coves de Vinromà",
    "SANT JORDI - URB. GOLF PANORAMICA": "Sant Jordi-Urbanización Golf Panorámica", "VILAFAMES - POL. INDUSTRIAL": "Vilafamés-Polígono Industrial",
    "ONDA - BETXI - VILA-REAL - ALQUERÍAS": "Onda-Betxí-Vila-real-Alqueries", "DEL TOYO": "El Toyo", "L' ALCUDIA - BENIMODO": "L'Alcúdia-Benimodo",
    "BUÑOL - P.I. LLANO DE BUÑOL": "Buñol-Polígono Llano de Buñol", "CANALS - L ALCUDIA": "Canals-L'Alcúdia", "QUARTELL - P.I. LA FOIA": "Quartell-Polígono La Foia",
    "QUART - BENAGER": "Quart-Benàger", "FONT DE LA FIGUERA": "La Font de la Figuera", "GENOVES": "El Genovés", "LLIRIA - P.I. LES CARRASES": "Llíria-Polígono Les Carrases",
    "LLOSA DE RANES": "La Llosa de Ranes", "POBLA DE FARNALS": "La Pobla de Farnals", "POBLA DEL DUC": "La Pobla del Duc", "CAMP DE TURIA I": "Camp de Túria I",
    "RIBA-ROJA - EL OLIVERAL": "Riba-roja-El Oliveral", "RIBA-ROJA - SECTOR 13": "Riba-roja-Sector 13", "VALENCIA - PERELLONET": "València-El Perellonet", "PINEDO 2_EDAR+ERA": "Pinedo 2",
    "CAMINOMORISCO-DEHESILLA-HUERTA-ACENA": "Caminomorisco-Dehesilla-Huerta-Aceña", "ALBUÑOL-LA RABITA-POZUELO": "Albuñol-La Rábita-El Pozuelo",
    "ALCUDIA DE GUADIX-ESFILIANA": "Alcudia de Guadix-Esfiliana", "HUETOR-SANTILLAN": "Huétor Santillán", "ROCIO (EL)": "El Rocío", "PALMA DEL CONDADO": "La Palma del Condado",
    "PATERNA DE LA RIVERA": "Paterna de Rivera", "PEÑARROYA-PUEBLO NUEVO": "Peñarroya-Pueblonuevo", "BERTAMIRANS": "Bertamiráns", "GANDARIO (BERGONDO)": "Gandarío (Bergondo)",
    "ARINS (SANTIAGO)": "Aríns (Santiago)", "AGUILLON (A RUA)": "Aguillón (A Rúa)", "XOBRE (POBRA DO CARAMIÑAL)": "Xobre (A Pobra do Caramiñal)", "LARACHA": "A Laracha",
    "POBRA DE TRIVES": "A Pobra de Trives", "ILLA DE AROUSA": "A Illa de Arousa", "PEÑON DEL CUERVO": "Peñón del Cuervo", "PINAR DEL PLANTIO": "Pinar del Plantío", "LA ESTACION": "La Estación",
    "SANTA Mª DE LA ALAMEDA": "Santa María de la Alameda", "JARABELTRÁN (CERRO DEL AGUILA)": "Jarabeltrán (Cerro del Águila)",
    "PLANTA EXP. TBC CARRION": "Planta Experimental TBC de Carrión", "PUEBLA DE CAZALLA": "La Puebla de Cazalla", "REAL DE LA JARA": "El Real de la Jara", "SAN JERONIMO": "San Jerónimo",
    "TORRES DE COTILLAS": "Las Torres de Cotillas", "ARBIZU-LACUNZA": "Arbizu-Lakuntza", "LEKUMBERRI-LARRAUN": "Lekunberri-Larraun", "FIGUERAS (RIA DEL EO)": "Figueras (Ría del Eo)",
    "CALA'N PORTER": "Cala en Porter", "COLONIA SANT PERE": "Colònia de Sant Pere", "COLONIA DE SANT JORDI": "Colònia de Sant Jordi", "PAGUERA": "Peguera", "SANTA PONCA": "Santa Ponça",
    "FONT DE SA CALA": "Font de Sa Cala", "PALMA I": "Palma I", "PORTO COLOM": "Portocolom", "SANTA MARGARITA": "Santa Margalida", "MIGJORN-GRAN": "Es Migjorn Gran", "ARGUINEGUIN": "Arguineguín",
    "BARRANCO LA VERGA": "Barranco La Verga", "MORRO-JABLE II": "Morro Jable II", "PLAYAS DE JANDIA": "Playas de Jandía", "JINAMAR": "Jinámar", "BAHIA FELIZ": "Bahía Feliz",
    "EDAR Comarcal del NorEste": "Comarcal del Noreste", "COMARCAL LOS LLANOS_EL PASO": "Comarcal Los Llanos-El Paso", "EDAR Comarcal Valle de La Orotava": "Comarcal Valle de La Orotava",
    "LA ESTACION DE LAS NAVAS DEL MARQUES": "La Estación de Las Navas del Marqués", "SOTILLO LA ADRADA": "Sotillo-La Adrada", "URBANIZACION EL ENCINAR": "Urbanización El Encinar",
    "ALDEA REY-CALZADA CALATRAVA": "Aldea del Rey-Calzada de Calatrava", "ALBERCA DE ZANCARA": "La Alberca de Záncara", "PUEBLANUEVA": "La Pueblanueva",
    "REAL DE SAN VICENTE": "El Real de San Vicente", "TORRE DE ESTEBAN HAMBRAN": "La Torre de Esteban Hambrán", "VENTAS DE RETAMOSA": "Las Ventas de Retamosa",
    "MONT-ROIG DEL CAMP (POBLE)": "Mont-roig del Camp (poble)", "MONT-ROIG DEL CAMP (COSTA)": "Mont-roig del Camp (costa)",
    "SANT JAUME DELS DOMENYS (CORNUDELLA)": "Sant Jaume dels Domenys (Cornudella)", "ALCANAR (LES CASES)": "Alcanar (Les Cases)",
}
# "EDAR DE", "ETAR de"... in front of the name.
PREFIX = re.compile(r"^(EDARi?|ETAR|ETBAR)\s+(DEL|DE|del|de)?\s*(?=\S)")


def words_of(names: dict[str, str]) -> dict[str, dict[str, str]]:
    """{province or "": {word without accents: how the municipalities write it, the most usual form}}."""
    seen: dict[str, dict[str, Counter]] = {}
    for code, name in names.items():
        for w in re.findall(r"[^\W\d_]+(?:·[^\W\d_]+)?", name):
            for k in (code[:2], ""):
                seen.setdefault(k, {}).setdefault(fold(w), Counter())[w[:1].upper() + w[1:]] += 1
    return {k: {w: max(sorted(c), key=c.get) for w, c in v.items()} for k, v in seen.items()}


def by_rule(name: str, province: str, words: dict) -> str:
    name = PREFIX.sub("", " ".join(name.split()))
    m = re.fullmatch(r"(.+?) ?\((EL|LA|LOS|LAS|L'|ELS|LES|O|A|OS|AS)\)", name)
    if m:
        name = m[2] + ("" if m[2].endswith("'") else " ") + m[1]
    name = re.sub(r"(?<=[^\W\d]{3})[.,_](?=[^\W\d])", "-", re.sub(r"\s*-\s*", "-", name))
    out, first = [], True
    for part in re.split(r"([^\W\d_]+(?:·[^\W\d_]+)?)", name):
        if not re.match(r"[^\W\d_]", part):
            first = first and not part.strip() or bool(re.search(r"[-(/]", part))
            out.append(part)
            continue
        low = part.lower()
        if re.fullmatch(r"[IVX]+", part) and len(part) > 1:
            out.append(part)
        elif low in LOWER and not first:
            out.append(low)
        elif part != part.upper():  # the few that come written
            out.append(part)
        else:
            out.append(words.get(province, {}).get(fold(part)) or words[""].get(fold(part)) or part[:1] + part[1:].lower())
        first = False
    return "".join(out).strip()


def plant_name(code: str, name: str, names: dict[str, str], words: dict, systems: dict[str, str]) -> str:
    """`names`: INE code -> name of the municipalities. `systems`: plant code -> name of its Catalan system."""
    for table in (WRITTEN, NAMES, SHARED_NAMES, REST_NAMES):
        if name in table:
            return table[name]
    town = names.get(owner(code) or "", "")
    m = re.fullmatch(r"(.+?) ?\((EL|LA|LOS|LAS|L'|ELS|LES|O|A|OS|AS)\)", name)
    plain = fold(f"{m[2]} {m[1]}" if m else name)
    for part in [town, *town.split(" / ")]:
        if part and fold(article_first(part)) == plain:
            return article_first(part)
    return systems[code].replace(" - ", "-") if code in systems else by_rule(name, (owner(code) or "")[:2], words)


def writer():
    """`plant_name` with the municipalities and the Catalan systems loaded: (code, name) -> how it is written."""
    names = {r[0]: r[1] for r in json.loads((WEB_DATA / "mapa_municipios.json").read_text(encoding="utf-8"))["munis"]["rows"]}
    words, sheets = words_of(names), served_by(load_interim_payload("gencat_depuradoras")["data"]["items"], names)
    systems = {code: "/".join(names_) for code, (names_, _) in sheets.items()}
    return lambda code, name: plant_name(code, name, names, words, {code: systems[join_key(code)]} if join_key(code) in systems else {})
