"""depuradoras_municipios.json: the urban waste water treatment plants of each municipality (MITECO, questionnaire 2023), for the line "Aguas residuales" of
the town page (web/home/facts.js edarHTML). Counts only, from the interim `miterd_edar`: the plants themselves are in depuradoras.json (map layer).

A plant belongs to the municipality it serves. Its code carries an INE code (ES + basin + INE + 7 digits + E): usually the municipality served, not the one where the
plant stands (Galindo, in Sestao, is Bilbao's). 30 codes are wrong or old (OWNER below), found on 22-12-2026 by comparing three signals: the code, the name of the plant and the
municipality under its coordinates. A municipality without a plant to its name is absent: it may well be served by a neighbour's (Pamplona), so the page says nothing.
In Cataluña the sheets of the Agència Catalana de l'Aigua (interim `gencat_depuradoras`) say which municipalities each plant serves, and they win over the code: Barcelona gets
Besòs, El Prat de Llobregat and Vallvidrera. Treatment and performance are always those of the questionnaire.
The exception is the one whose sewers were declared "without a treatment plant" (interim `no_plant`): the page says so, for the whole municipality or for the villages of PLACES.
Format: see docs/DATA_CONTRACTS.md "depuradoras_municipios.json".
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from ..core.store import WEB_DATA, load_interim_payload, write_web
from .depuradoras import ATTRIBUTION, LICENSE, SOURCE, TREATMENTS

REQUIRES = ["miterd_edar", "gencat_depuradoras", "mapa_municipios.json"]
PRODUCES = ["depuradoras_municipios.json"]

MAX_BYTES = 80_000
CATALAN = ("08", "17", "25", "43")
ACA = ("Municipios que sirve cada depuradora de Cataluña: Generalitat de Catalunya, Departament de Territori, Habitatge i Transició Ecològica, Agència Catalana de l'Aigua, "
       "fichas de los sistemas de saneamiento, la última del {date} (Llicència oberta d'ús d'informació - Catalunya).")
# Plant code -> INE code of the municipality it serves, where the code says another one (None: no way to tell). The plant is named after the municipality.
OWNER = {
    "ES10466670000000E": "46045",   # Barxeta (no such INE code)
    "ES9117103001000E": "17103",    # Pantans de Montbarbat, in Maçanet de la Selva (a digit short)
    "ES9117142000601E": "17142",    # Quart (a digit short)
    # municipalities split from another one that still carry the old code
    "ES11060150013010E": "06902", "ES11060150017010E": "06901",  # Pueblonuevo del Guadiana, Valdelacalzada (Badajoz)
    "ES11101800010011E": "10901",   # Rosalejo (Talayuela)
    "ES12270130101010E": "27902",   # Burela (Cervo)
    "ES1230120001010E": "23905",    # Arroyo del Ojanco (Beas de Segura)
    "ES12360610500010E": "36901",   # Illa de Arousa (Vilanova de Arousa)
    "ES1290150010010E": "29902",    # Villanueva de la Concepción (Antequera)
    "ES13280270001010E": "28902",   # Puentes Viejas (Buitrago del Lozoya)
    "ES1410790005020E": "41902",    # Isla Mayor (La Puebla del Río)
    "ES8020030010010E": "02901",    # Pozo Cañada (Albacete)
    "ES9081810001010E": "08902",    # Vilanova del Vallès (La Roca del Vallès)
    # the code of a neighbour, or of the municipality where the plant stands
    "ES15311530010990E": "31250",   # Bera (Lesaka)
    "ES16010310002010E": "01022",   # Elciego (Laguardia)
    "ES16010520001010E": "01057",   # Villabuena de Álava (Samaniego)
    "ES16480550006010E": "48092",   # Bedia (Lemoa)
    "ES16480770003010E": "48043",   # Gorliz (Plentzia)
    "ES17261300002010E": "26027",   # Berceo (San Millán de la Cogolla)
    "ES3330330380000E": "33058",    # Riosa (Lena)
    "ES8191300004010E": "19262",    # Tamajón (Guadalajara, the capital)
    "ES9080180002010E": "08141",    # Navàs (Balsareny)
    "ES9080460001010E": "08181",    # La Roca del Vallès (Cardedeu)
    "ES9081070012010E": "08248",    # Santa Eulàlia de Ronçana (Lliçà d'Amunt)
    "ES9082360001010E": "08237",    # Sant Quirze de Besora (Sant Quintí de Mediona)
    "ES9083020001010E": "08102",    # Igualada (Vilanova del Camí)
    "ES9171100007010E": "17118",    # Palamós (Mont-ras)
    "ES9252150001010E": "25234",    # Tremp (Talarn)
    "ES9431400003010E": "43163",    # El Vendrell (Santa Oliva)
    "ES1290040001011E": None,       # Bajo Guadalhorce: stands in Málaga, coded as Alfarnatejo, 33 km away
    # agglomerations without a plant that carry the code of the municipality they split from (San José del Valle: a code that never existed)
    "ES11100760001010E": "10903",   # Alagón del Río (Galisteo)
    "ES1110210003020E": "11903",    # San Martín del Tesorillo (Jimena de la Frontera)
    "ES1119000001010E": "11902",    # San José del Valle (Jerez de la Frontera)
    "ES1410950002010E": "41904",    # El Palmar de Troya (Utrera)
}
# Agglomerations declared without a plant that have, or may have, one that serves them: Poio-Sanxenxo is Raxó and Samieira (the town of Poio goes to Os Praceres, in Pontevedra);
# Artesa de Lleida opened its own in 2023 (Agència Catalana de l'Aigua); La Canonja agreed in 2014 to send its water to the plant of a factory.
SERVED = {"ES12360410412010E", "ES9250330001010E", "ES9439070001010E"}
# Agglomerations without a plant that are one village and not the municipality: the page names them. The rest carry the name of the municipality (read one by one on 23-12-2026).
PLACES = {
    "ES1181320003010E": ["Tiena", "Olivares"], "ES1230810006010E": ["Cortijos Nuevos"],             # Moclín, Segura de la Sierra
    "ES2220060002010E": ["Candanchú"], "ES2220780002010E": ["Canfranc-Estación"],                   # Aísa, Canfranc
    "ES2229010002010E": ["Hecho"], "ES2229070001010E": ["Aínsa"],                                   # Valle de Hecho, Aínsa-Sobrarbe
    "ES7342250001010E": ["Calabazanos"], "ES8169030001010E": ["Valera de Abajo"],                   # Villamuriel de Cerrato, Las Valeras
}
# Villages without a plant in a municipality that has one: the line names them after its plants. In Guillena the plant is that of Las Pajanosas.
VILLAGES = {
    "ES11061530004010E": ["Valdivia"], "ES1110060009010E": ["Jédula"], "ES1140070002010E": ["Albendín"],      # Villanueva de la Serena, Arcos de la Frontera, Baena
    "ES1410490002010E": ["el núcleo de Guillena"], "ES8020370006010E": ["Isso"],                                # Guillena, Hellín
}
# Not a declaration of "no plant": the row of Portinatx (Sant Joan de Labritja) does not say so and has a capacity; only its treatment is blank.
BLANK = {"ES4070500005010E"}
# Rows about two or three places, whose code only names the first: the other municipalities, or a village of another one ([code, village]).
ALSO = {
    "ES1140570002010E": ["14040"], "ES1180270001010E": ["18076"], "ES1180710002010E": ["18143"],               # Montalbán de Córdoba, Fonelas, Nigüelas
    "ES1210230001010E": ["21017"], "ES1230140001010E": ["23057"], "ES1230190001010E": ["23064"],               # Calañas, Lupión, Noalejo
    "ES1230720004010E": ["23071"], "ES1290280002010E": ["29074"], "ES1410620002010E": ["41037"],               # Puente de Génave, Montejaque, Los Corrales
    "ES1410920002010E": ["41099"], "ES8450590001010E": ["45026", "45078"],                                      # Villanueva del Río y Minas; Cabañas de Yepes and Huerta de Valdecarábanos
    "ES1140450001010E": [["14038", "Navas del Selpillar"]], "ES1410950002010E": [["41095", "Guadalema de los Quintero"]],  # Lucena, Utrera
}
# Only the plants whose name goes out: those that declare a poor performance in a municipality with several. The source writes them in capitals and mostly without accents.
NAMES = {
    "CUEVAS DE ALMANZORA": "Cuevas del Almanzora", "EL EJIDO": "El Ejido", "LOS BARRIOS": "Los Barrios", "GUADIARO": "Guadiaro", "SAN ROQUE": "San Roque",
    "MATALASCAÑAS": "Matalascañas", "MAZAGON": "Mazagón", "BALCON TAJO OESTE": "Balcón Tajo Oeste", "CIUDALCAMPO": "Ciudalcampo", "PORTOCRISTO": "Porto Cristo",
    "AEROPUERTO FUERTEVENTURA": "Aeropuerto de Fuerteventura", "PUERTO DEL ROSARIO": "Puerto del Rosario", "EDAR Parque La Reina": "Parque La Reina",
    "ETAR de Los Gigantes": "Los Gigantes", "MONTE BOYAL (CASARRUBIOS DEL MONTE)": "Monte Boyal",
}


# Names of Catalan systems that the rule of `system_name` does not write well.
SYSTEM_NAMES = {
    "BAGÀ/GUARDIOLA B.": "Bagà/Guardiola de Berguedà", "VILA-SECA/SALOU": "Vila-seca/Salou", "CAN MASSUET- EL FAR": "Can Massuet-El Far", "PUIG-REIG": "Puig-reig",
    "TORREFARRERA I TORRE-SERONA": "Torrefarrera i Torre-serona", "VIELHA E MIJARAN": "Vielha e Mijaran", "BELL-LLOC D'URGELL": "Bell-lloc d'Urgell", "PALAU-SAVERDERA": "Palau-saverdera",
}
# Main settlement of the municipalities that are not called like it, as the sheets write it (elsewhere the name of the municipality, or the mark "(Capital)", is enough).
TOWN = {
    "08013": "Avinyó Nou", "08041": "Barriada Nova", "08065": "Múnia", "08086": "Corró d'Avall",   # Avinyonet del Penedès, Canovelles, Castellví de la Marca, Les Franqueses del Vallès
    "08286": "Torre Baixa", "17137": "Mata", "17902": "Vullpellac",                                 # La Torre de Claramunt, Porqueres, Forallac
}
# Codes of the questionnaire with a digit short (see OWNER) -> the agglomeration in the sheets.
SHEET_CODE = {"ES9117103001000E": "9171030010010", "ES9117142000601E": "9171420006010"}


def fold(text: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("·", "")) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def article_first(name: str) -> str:
    """"PRAT DE LLOBREGAT, EL" -> "EL PRAT DE LLOBREGAT"."""
    m = re.fullmatch(r"(.+), (l'|el|la|els|les)", name.strip(), re.I)
    return m[2] + ("" if m[2].endswith("'") else " ") + m[1] if m else name.strip()


def system_name(name: str) -> str:
    """Name of a Catalan system, that the source writes in capitals: "HOSPITALET DE L'INFANT, L'" -> "L'Hospitalet de l'Infant"."""
    if name in SYSTEM_NAMES:
        return SYSTEM_NAMES[name]
    out: list[str] = []
    for w in re.split(r"([ /-]+)", article_first(name).lower()):
        first = not out or "/" in out[-1] or "-" in out[-1]
        m = re.fullmatch(r"([dl]')(.+)", w)
        if m:
            w = (m[1].capitalize() if first else m[1]) + m[2].capitalize()
        elif first or w not in ("de", "del", "dels", "la", "el", "els", "les", "i", "en"):
            w = w[:1].upper() + w[1:]
        out.append(w)
    return "".join(out)


def _covers_town(code: str, name: str, settlements: str | None) -> bool:
    """Whether the settlements a plant serves include the main one of the municipality: TOWN, the one marked "(Capital)" or one that shares a word with its name (None: the sheet
    does not split the municipality). Industrial estates do not count."""
    if settlements is None or "(Capital)" in settlements:
        return True
    if code in TOWN:
        return f" {fold(TOWN[code])} " in f" {fold(settlements)} "
    words = {w for w in fold(name).split() if len(w) > 3 and w not in ("sant", "santa", "vall", "valls", "masies", "torre", "pont")} or set(fold(name).split())
    return any(words & set(fold(s).split()) for s in settlements.split(";") if not re.match(r"(pol\.|pol[ií]gon|urb\.|urbanitzaci)", s.strip(), re.I))


def served_by(aca: list, names: dict[str, str]) -> dict:
    """{agglomeration code without padding: (names of its systems, {INE code: the plant serves its town})} from the items of `gencat_depuradoras`. `names`: INE code -> name."""
    index = {fold(article_first(p)): c for c, n in names.items() if c[:2] in CATALAN for p in n.split("/")}
    out: dict[str, tuple[list, dict]] = {}
    for code, system, towns in aca:
        systems, where = out.setdefault(join_key(code), ([], {}))
        systems.append(system_name(system))
        for town, settlements in towns:
            c = index.get(fold(article_first(town)))
            if c is None:
                if town != "FRANÇA":  # Puigcerdà also serves a town across the border
                    raise ValueError(f"depuradoras_municipios.json: {town!r}, served by {system!r}, is not a Catalan municipality")
                continue
            where[c] = where.get(c, False) or _covers_town(c, names[c], settlements)
    return out


def join_key(code: str) -> str:
    """The same agglomeration in both sources: ES09081940001010 (ACA) and ES9081940001010E (MITECO)."""
    return SHEET_CODE.get(code) or re.sub(r"^ES0?", "", code).rstrip("E")


def owner(code: str) -> str | None:
    """INE code of the municipality a plant serves: OWNER, or the five digits before the last seven of its code."""
    if code in OWNER:
        return OWNER[code]
    m = re.fullmatch(r"ES\d*(\d{5})\d{7}E\d?", code)
    if not m:
        raise ValueError(f"depuradoras_municipios.json: plant code {code!r} carries no INE code (add it to OWNER)")
    return m.group(1)


def without_plant(rows: list, known: set[str], own: set[str], sheet: set[str] = frozenset()) -> tuple[dict, dict]:
    """({code: {s: 1, or the villages}}, {code: villages}): the municipalities whose sewers were declared without a treatment plant and that have no plant to their name, and the villages
    without one of those that have it (`own`). `sheet`: those a sheet of Cataluña gives a plant to; it wins over the declaration.

    A row that also declares a treatment level is left out (20 of 183): there the plant exists but was broken, idle or being built (Palos de la Frontera, Orcera, Doña Mencía, which
    has worked again since 2021), so "no plant" would mislead; found on 23-12-2026 against the news and the regional government's notes."""
    by: dict[str, list] = {}
    villages: dict[str, list] = {}
    for r in rows:
        if r[4] is not None or r[0] in SERVED or r[0] in BLANK:
            continue
        also = [(x, None) if isinstance(x, str) else (x[0], [x[1]]) for x in ALSO.get(r[0], [])]
        for c, places in [(owner(r[0]), PLACES.get(r[0]) or VILLAGES.get(r[0])), *also]:
            if c not in known:
                raise ValueError(f"depuradoras_municipios.json: {r[0]} {r[1]!r} points to {c}, not a municipality (add it to OWNER)")
            if c not in own:
                by.setdefault(c, []).append(places)
            elif places:
                villages.setdefault(c, []).extend(places)
            elif c not in sheet:
                raise ValueError(f"depuradoras_municipios.json: {r[0]} {r[1]!r} has no plant and {c} has one: name the village (VILLAGES) or say who takes its water (SERVED)")
    return {c: {"s": 1 if None in v else [p for places in v for p in places]} for c, v in by.items()}, villages


def build_doc(payload: dict, known: dict[str, str], aca: dict | None = None) -> dict:
    """`known`: INE code -> name of the municipalities. {code: {t: [primary, secondary, stricter], b?: plants with a poor performance, w?: their names when there are more plants, x?: plants without the data}},
    or {code: {s}} for those declared without a plant (without_plant); v?: the villages without one of a municipality that has plants. With `aca`, a Catalan municipality served by a plant that carries another one's code also has n: the names of all
    its plants, and p: 1 when none of them serves the town itself, only other settlements of the municipality."""
    sheets = served_by(aca["items"], known) if aca else {}
    by: dict[str, list] = {}
    counted = []
    for i in payload["items"]:
        c = owner(i[0])
        where = list(sheets[join_key(i[0])][1]) if join_key(i[0]) in sheets else [c] if c else []
        for c in where:
            if c not in known:
                raise ValueError(f"depuradoras_municipios.json: {i[0]} {i[1]!r} points to {c}, not a municipality (add it to OWNER)")
            by.setdefault(c, []).append(i)
        if where:
            counted.append(i)
    out = {}
    for c in sorted(by):
        plants = sorted(by[c], key=lambda i: -(i[4] or 0))
        guest = any(owner(i[0]) != c for i in plants)  # a plant with the code of another municipality: only from the sheets of Cataluña
        name = {i[0]: "/".join(sheets[join_key(i[0])][0]) if join_key(i[0]) in sheets else NAMES.get(i[1]) for i in plants}
        t = [sum(i[7] == k for i in plants) for k in TREATMENTS]
        if sum(t) != len(plants):
            raise ValueError(f"depuradoras_municipios.json: a plant of {c} has no treatment level")
        row: dict = {"t": t}
        bad = [name[i[0]] for i in plants if i[8] is True]
        if bad:
            row["b"] = len(bad)
            if len(plants) > 1:
                if None in bad:
                    raise ValueError(f"depuradoras_municipios.json: a plant of {c} with a poor performance has no name (add it to NAMES)")
                row["w"] = sorted(bad)
        none = sum(i[8] is None for i in plants)
        if none:
            row["x"] = none
        if guest:
            row["n"] = [name[i[0]] for i in plants]
            if not any(sheets[join_key(i[0])][1][c] for i in plants):
                row["p"] = 1
        out[c] = row
    none, villages = without_plant(payload["no_plant"], known, set(out), {c for s in sheets.values() for c in s[1]})
    for c, v in villages.items():
        out[c]["v"] = v
    out.update(none)
    out = {c: out[c] for c in sorted(out)}
    meta = {"attribution": ATTRIBUTION, "license": LICENSE, "source": SOURCE, "plants": len(counted), "bad": sum(i[8] is True for i in counted)}
    if aca:
        meta["aca"] = ACA.format(date="-".join(reversed(aca["date"].split("-"))))
    return {"meta": meta, "year": payload["year"], "municipios": out}


def build() -> None:
    mapa = json.loads((WEB_DATA / "mapa_municipios.json").read_text(encoding="utf-8"))
    doc = build_doc(load_interim_payload("miterd_edar")["data"], {r[0]: r[1] for r in mapa["munis"]["rows"]}, load_interim_payload("gencat_depuradoras")["data"])
    write_web("depuradoras_municipios.json", doc)
    rows = [r for r in doc["municipios"].values() if "t" in r]
    print(f"    depuradoras_municipios: {len(rows)} municipalities, {doc['meta']['plants']} plants, {doc['meta']['bad']} with a poor performance declared; {sum('n' in r for r in rows)} served by a "
          f"neighbour's plant ({sum('p' in r for r in rows)} only in part); {len(doc['municipios']) - len(rows)} without a plant and {sum('v' in r for r in rows)} with a village without one")


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "depuradoras_municipios.json"
    if not path.exists():
        return [("NOTE", "depuradoras_municipios.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    plants = json.loads((web / "depuradoras.json").read_text(encoding="utf-8"))
    known = {r[0] for r in json.loads((web / "mapa_municipios.json").read_text(encoding="utf-8"))["munis"]["rows"]}
    return check_doc(doc, plants, known, path.stat().st_size)


def check_doc(doc: dict, plants: dict, known: set[str], size: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    none = {c: r for c, r in (doc.get("municipios") or {}).items() if "s" in r}
    rows = {c: r for c, r in (doc.get("municipios") or {}).items() if c not in none}
    bad = [c for c, r in rows.items() if c not in known or len(r.get("t") or []) != 3 or sum(r["t"]) < 1 or r.get("b", 0) + r.get("x", 0) > sum(r["t"])
           or ("w" in r) != (r.get("b", 0) > 0 and sum(r["t"]) > 1) or len(r.get("w") or []) not in (0, r.get("b", 0))
           or ("n" in r and (c[:2] not in CATALAN or len(r["n"]) != sum(r["t"]) or not all(r["n"]) or len(set(r["n"])) != len(r["n"]))) or ("p" in r and "n" not in r)
           or ("v" in r and not (r["v"] and all(isinstance(p, str) and p for p in r["v"])))]
    line(len(rows) > 1800 and not bad, f"depuradoras_municipios.json: {len(rows)} municipalities with a plant, each a known INE code and coherent counts (bad: {bad[:3]})")
    odd = [c for c, r in none.items() if c not in known or set(r) != {"s"} or not (r["s"] == 1 or (isinstance(r["s"], list) and r["s"] and all(isinstance(p, str) and p for p in r["s"])))]
    line(len(none) > 100 and not odd, f"depuradoras_municipios.json: {len(none)} municipalities declared without a plant, each a known INE code without plants (bad: {odd[:3]})")
    lost = sum(v is None for v in OWNER.values())
    meta = doc.get("meta") or {}
    n, b = meta.get("plants"), meta.get("bad")
    line(sum(sum(r["t"]) for r in rows.values()) >= (n or 0) > 0 and "Agència Catalana de l'Aigua" in meta.get("aca", ""), "depuradoras_municipios.json: every plant is in a municipality and the Catalan source is credited")
    line(n == len(plants["items"]) - lost and b == sum(i[8] is True for i in plants["items"]), f"depuradoras_municipios.json: {n} plants and {b} with a poor performance, those of depuradoras.json but {lost}")
    line(doc.get("year") == plants["meta"]["year"] and (doc.get("meta") or {}).get("attribution") == plants["meta"]["attribution"], "depuradoras_municipios.json: year and credit of depuradoras.json")
    line(size <= MAX_BYTES, f"depuradoras_municipios.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    return out
