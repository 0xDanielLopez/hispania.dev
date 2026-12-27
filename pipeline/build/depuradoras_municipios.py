"""depuradoras_municipios.json: the urban waste water treatment plants of each municipality (MITECO, questionnaire 2023), for the line "Aguas residuales" of
the town page (web/home/facts.js edarHTML). Counts only, from the interim `miterd_edar`: the plants themselves are in depuradoras.json (map layer).

A plant belongs to the municipality it serves. Its code carries an INE code (ES + basin + INE + 7 digits + E): usually the municipality served, not the one where the
plant stands (Galindo, in Sestao, is Bilbao's). 32 codes are wrong or old (OWNER below), found on 22-12-2026 by comparing three signals: the code, the name of the plant and the
municipality under its coordinates. A municipality without a plant to its name is absent: it may well be served by a neighbour's (Pamplona), so the page says nothing.
In Cataluña the sheets of the Agència Catalana de l'Aigua (interim `gencat_depuradoras`) say which municipalities each plant serves, and they win over the code: Barcelona gets
Besòs, El Prat de Llobregat and Vallvidrera. In Andalucía the settlements of each agglomeration (interim `boja_aglomeraciones`, from the official gazette) and in the Basque Country the map of the
water agency (interim `ura_aglomeraciones`, completed by hand with BASQUE) do the same, except that there the declaration "without a treatment plant" of a municipality wins. In the Comunitat Valenciana it is the municipal data bank of the
Generalitat (interim `argos_depuradoras`), joined by the name of the plant and its municipality, and in the rest of Spain the inventories of the river basin authorities (interim
`pigss_aglomeraciones`, only agglomerations of 10,000 population equivalent or more and some others), the register of Augas de Galicia (interim `augas_galicia`), the notes and plans of NOTICES
and, for the other plants, the towns that their own name lists (NAMED). Treatment and
performance are always those of the questionnaire.
The exception is the one whose sewers were declared "without a treatment plant" (interim `no_plant`): the page says so, for the whole municipality or for the villages of PLACES.
Format: see docs/DATA_CONTRACTS.md "depuradoras_municipios.json".
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from ..core.store import WEB_DATA, load_interim_payload, write_web
from ..sources.pigss_aglomeraciones import rows
from .depuradoras import ATTRIBUTION, LICENSE, SOURCE, TREATMENTS

REQUIRES = ["miterd_edar", "gencat_depuradoras", "boja_aglomeraciones", "ura_aglomeraciones", "argos_depuradoras", "pigss_aglomeraciones", "augas_galicia", "mapa_municipios.json"]
PRODUCES = ["depuradoras_municipios.json"]

MAX_BYTES = 110_000
STATE = {2023: 2022}  # each questionnaire describes the plants on 31 December of the year before (MITECO: "estado de avance de la Directiva 91/271/CEE a fecha 31/12/2022")
CATALAN = ("08", "17", "25", "43")
ANDALUSIAN = ("04", "11", "14", "18", "21", "23", "29", "41")
BASQUE_COUNTRY = ("01", "20", "48")
VALENCIAN = ("03", "12", "46")
ACA = ("Municipios que sirve cada depuradora de Cataluña: Generalitat de Catalunya, Departament de Territori, Habitatge i Transició Ecològica, Agència Catalana de l'Aigua, "
       "fichas de los sistemas de saneamiento, la última del {date} (Llicència oberta d'ús d'informació - Catalunya).")
BOJA = ("Municipios que comparten depuradora en Andalucía: Junta de Andalucía, Orden de 6 de agosto de 2026 (BOJA 155), aglomeraciones urbanas. "
        "Información obtenida del Portal de la Junta de Andalucía (CC BY 3.0).")
URA = "Municipios que comparten depuradora en el País Vasco: Agencia Vasca del Agua (URA), aglomeraciones urbanas vigentes, consulta del {date} (CC BY 4.0)."
ARGOS = ("Municipios que sirve cada depuradora de la Comunitat Valenciana: EPSAR (Entitat Pública de Sanejament d'Aigües Residuals), a través de ARGOS, Generalitat Valenciana, datos de {year}, "
         "consultados el {date}. Relación reordenada por municipio en esta web, que la Generalitat y EPSAR no respaldan.")
PIGSS = ("Municipios que comparten depuradora: inventarios de aglomeraciones urbanas de las confederaciones hidrográficas (2024) y del Govern de les Illes Balears (2026), publicados por el Ministerio para la Transición "
         "Ecológica y el Reto Demográfico. En algunas plantas: Comunidad de Madrid (6-04-2024 y 12-2022; BOCM de 21-03-2026), Junta de Comunidades de Castilla-La Mancha (28-12-2023), Gobierno de La Rioja, Gobierno de Cantabria (19-11-2014), "
         "Consorcio de Aguas de Asturias, Junta de Castilla y León (20-08-2021) y BOE (BOE-A-2011-13028, BOE-B-2025-15822 y BOE-B-2025-41242), consultados el 23-12-2026; en otras, los municipios que nombra la propia planta en el cuestionario.")
AUGAS = "Municipios que comparten depuradora en Galicia: Augas de Galicia (Xunta de Galicia), Registro oficial de aglomeraciones urbanas, 3-11-2025, consultado el 23-12-2026."
CANARIAS = ("Municipios que comparten depuradora en Canarias: Gobierno de Canarias, planes hidrológicos de Gran Canaria (Decreto 370/2023), Lanzarote (Decreto 110/2024) y La Palma (Decreto 6/2025); en Tenerife, ACUAES (informe de viabilidad de 8-07-2021, publicado por el MITECO), Boletín Oficial de Canarias 18/2016 y BOE-A-2017-5383; "
            "consultados el 23-12-2026. En otras plantas, los municipios que nombra la propia planta en el cuestionario.")
# Plants below the size of those inventories, or left out of them, that an official note says whom they serve. Guatén: "ubicadas en Torrejón de Velasco, y dan servicio, además, a los municipios de Griñón, Torrejón de
# la Calzada, Cubas de la Sagra y Casarrubuelos" (https://www.comunidad.madrid/noticias/2024/04/06/comunidad-madrid-invierte-casi-19-millones-ampliacion-edar-guaten-aumenta-65-su-capacidad-tratamiento).
# Canarias, the plan of each island (CANARIAS): "EDAR Sureste (aguas de municipios de Agüimes, Ingenio y Santa Lucía de Tirajana)" (Gran Canaria, p. 185), "EDAR Arrecife (aguas del municipio de San Bartolomé y de
# Arrecife)" (Lanzarote, p. 160), and the plant Breñas-Mazo under Breña Alta and Breña Baja (La Palma, p. 150: Mazo itself has only septic tanks). Left out: Santa Brígida (the plan names it in Jinámar once and
# leaves it out once) and Icod (no official text says who is connected today).
NOTICES = {
    "ES13281500001010": "28150 Torrejón de Velasco, 28066 Griñón, 28149 Torrejón de la Calzada, 28050 Cubas de la Sagra, 28036 Casarrubuelos",
    "ES5350020002010": "35002 Agüimes, 35011 Ingenio, 35022 Santa Lucía de Tirajana",
    "ES5350040003010": "35004 Arrecife, 35018 San Bartolomé",
    "ES5380090002010": "38009 Breña Baja, 38008 Breña Alta",
    # Tenerife: the feasibility report of the works in La Orotava (ACUAES, 8-07-2021): the sewers of both towns join "la red que drena hasta la EDAR del Valle de La Orotava", for a third of the waste water
    # (https://www.miteco.gob.es/es/agua/planes-y-estrategias/informes-de-viabilidad-de-obras-hidraulicas/iv_colectoresvalleorotava_web_miterd_tcm30-529709.pdf); the plant of the Noreste is run "en colaboración con los
    # Ayuntamientos de La Laguna, Tacoronte y Tegueste" (BOC 18/2016, https://www.gobiernodecanarias.org/boc/2016/018/004.html); Buenos Aires takes "las aguas residuales provenientes de la zona alta de la ciudad de Santa
    # Cruz de Tenerife, San Cristóbal de La Laguna y El Rosario" (BOE-A-2017-5383). Left out: Santa Úrsula, connected after the end of 2022.
    "ES5380280200010": "38028 Puerto de la Cruz, 38026 La Orotava (parcial), 38031 Los Realejos (parcial)",
    "ES5380230130522": "38023 San Cristóbal de La Laguna, 38043 Tacoronte, 38046 Tegueste",
    "ES5380230500010": "38023 San Cristóbal de La Laguna, 38038 Santa Cruz de Tenerife, 38032 El Rosario",
    # "Esta EDAR da servicio a los municipios de Torres de la Alameda, Valverde de Alcalá, Corpa, Santorcaz, Anchuelo y Villalbilla" (annex of the general plan of Santorcaz, December 2022,
    # https://www.comunidad.madrid/transparencia/sites/default/files/regulation/documents/decreto_170_1998_saneamiento.pdf).
    "ES13281540002010": "28154 Torres de la Alameda, 28172 Villalbilla, 28166 Valverde de Alcalá, 28048 Corpa, 28136 Santorcaz, 28012 Anchuelo",
    # The agreement on the waste water of the estates of Nuevo Baztán (BOCM 21-03-2026, https://www.bocm.es/boletin/CM_Orden_BOCM/2026/03/21/BOCM-20260321-3.PDF): the town and two estates, to the plant of Ambite.
    "ES13280110001010": "28011 Ambite, 28100 Nuevo Baztán",
    # One agglomeration, "Guadalajara/Marchamalo" (BOE-A-2011-13028), and the town hall of Guadalajara says that its plant treats the waste water of both (16-09-2021, https://www.guadalajara.es/es/noticia/guadalajara-y-marchamalo-sellan-un-nuevo-acuerdo-en-materia-de-agua-que-actualiza-el-de-1999-y-lo-vincula-a-consumo-y-costes-reales.html).
    "ES8191300001010": "19130 Guadalajara, 19171 Marchamalo",
    # "presta servicio a los municipios de Alameda de La Sagra, Cobeja, Pantoja, Villaluenga y Yuncler" (Junta de Comunidades de Castilla-La Mancha, 28-12-2023,
    # https://www.castillalamancha.es/actualidad/notasdeprensa/el-gobierno-regional-celebra-el-final-del-proyecto-de-cementerio-nuclear-para-villar-de-canas-que-el).
    "ES8450510001010": "45051 Cobeja, 45002 Alameda de la Sagra, 45128 Pantoja, 45188 Villaluenga de la Sagra, 45203 Yuncler",
    # "procede de las poblaciones de Caparroso, Peralta, Marcilla, Falces y Funes (Navarra)" (BOE-B-2025-41242, the discharge permit of the plant).
    "ES15311070001010": "31107 Funes, 31202 Peralta, 31065 Caparroso, 31163 Marcilla, 31104 Falces",
    # "recogiendo los vertidos de los municipios de Cuzcurrita de Rio Tirón, Tirgo, Cihuri, Anguciana, Santo Domingo de la Calzada, Bañares, Castañares de Rioja, Casalarreina y Haro" (Gobierno de La Rioja, seen on
    # 23-12-2026, https://www.larioja.org/consorcio-aguas/es/depuracion/instalaciones/depuradoras-servicio/d-r-haro-bajo-oja-tiron).
    "ES17260710001010": "26071 Haro, 26138 Santo Domingo de la Calzada, 26056 Cuzcurrita de Río Tirón, 26148 Tirgo, 26049 Cihuri, 26013 Anguciana, 26024 Bañares, 26043 Castañares de Rioja, 26042 Casalarreina",
    # "presta servicio a los concejos de Castropol y Vegadeo" (Consorcio de Aguas de Asturias, seen on 23-12-2026, https://consorcioaa.com/infraestructuras/saneamiento/ria-del-eo/).
    "ES3330170000000": "33017 Castropol, 33074 Vegadeo",
    # "recoge las aguas residuales de estos dos municipios" (Junta de Castilla y León, 20-08-2021, https://comunicacion.jcyl.es/web/jcyl/Comunicacion/es/Plantilla100Detalle/1281372051501/NotaPrensa/1285085110098/Comunicacion).
    "ES7241960010010": "24196 Vega de Espinareda, 24070 Fabero",
    # Four villages of Campoo de Enmedio: Nestares, Requejo, Matamorosa and Bolmir (BOE-B-2025-15822).
    "ES6390590001010": "39059 Reinosa, 39027 Campoo de Enmedio (parcial)",
}
# A municipality that a plant of those inventories also serves and that they do not name. San Pantaleón was opened for "los municipios de la margen izquierda del río Asón (Bárcena de Cicero,
# Escalante, Argoños, Santoña, Noja y Hazas de Cesto)" (Gobierno de Cantabria, 19-11-2014, https://www.cantabria.es/detalle/-/journal_content/56_INSTANCE_DETALLE/16413/3116593), and of Bárcena it takes one village, Gama (MARE,
# the company that runs it: https://www.mare.es/que-hacemos/agua/listado-edars/-/asset_publisher/asNro8SX9UYh/content/e-d-a-r-san-pantaleon?p_r_p_assetEntryId=72228).
ADDED = {"ES6390060001010": "39009 Bárcena de Cicero (parcial)"}
# The rest of Spain, plants outside those inventories: the municipalities that the questionnaire names in the plant itself ("MANZANARES-MEMBRILLA"), read one by one on 23-12-2026. Where another source says whom a plant
# serves, the name agrees in 76 of 79 cases, and the other three are not lists of towns ("VELEZ-MALAGA"). Left out: Etxarri-Aranatz (one town) and Los Llanos-El Paso (the plan of La Palma gives El Paso only septic tanks).
NAMED = {
    "ES7050220001020": "05022 El Barraco, 05211 San Juan de la Nava",
    "ES11061320001010": "06132 Torremayor, 06046 Esparragalejo, 06058 La Garrovilla",
    "ES11100140001010": "10014 Aldeanueva de la Vera, 10068 Cuacos de Yuste",
    "ES11100150001010": "10015 Aldeanueva del Camino, 10080 Gargantilla",
    "ES11101000001010": "10100 Hoyos, 10003 Acebo",
    "ES11101480001010": "10148 Plasencia, 10107 Jerte, 10035 Cabezuela del Valle, 10130 Navaconcejo, 10147 Piornal",
    "ES11101870001010": "10187 Torre de Don Miguel, 10039 Cadalso, 10071 Descargamaría, 10156 Robledillo de Gata, 10171 Santibáñez el Alto",
    "ES11102050001990": "10205 Valverde del Fresno, 10072 Eljas",
    "ES11102110001010": "10211 Villanueva de la Sierra, 10185 Torrecilla de los Ángeles, 10093 Hernán-Pérez",
    "ES11102120001010": "10212 Villanueva de la Vera, 10204 Valverde de la Vera",
    "ES8130040001010": "13004 Albaladejo, 13081 Terrinches, 13069 Puebla del Príncipe",
    "ES8130090001010": "13009 Aldea del Rey, 13027 Calzada de Calatrava",
    "ES8130230001010": "13023 Bolaños de Calatrava, 13013 Almagro",
    "ES8130380001010": "13038 Chillón, 13011 Almadén",
    "ES8130530003010": "13053 Manzanares, 13054 Membrilla",
    "ES8130570001010": "13057 Montiel, 13076 Santa Cruz de los Cáñamos",
    "ES8130900001010": "13090 Villamanrique, 13014 Almedina, 13084 Torre de Juan Abad",
    "ES8162480001010": "16248 Villalpardo, 16271 Villarta, 16098 El Herrumblar",
    "ES8162630003010": "16263 Villar de Olalla, 16905 Arcas",
    "ES8162700001010": "16270 Villarrubio, 16217 Tribaldos, 16218 Uclés",
    "ES8169090006010": "16909 Sotorribas, 16122 Mariana, 16280 Zarzuela",
    "ES8190210001010": "19021 Almoguera, 19107 Driebes, 19176 Mazuecos, 19007 Albares",
    "ES2222250002020": "22225 Tamarite de Litera, 22009 Albelda, 22016 Alcampell",
    "ES13280570001020": "28057 Fresno de Torote, 28122 Ribatejada",
    "ES13280860001012": "28086 El Molar, 28168 El Vellón, 28108 Pedrezuela",
    "ES13281100001010": "28110 Perales de Tajuña, 28146 Tielmes",
    "ES15310120001010": "31012 Allo, 31080 Dicastillo",
    "ES15310320001010": "31032 Arguedas, 31249 Valtierra",
    "ES15310670001010": "31067 Carcastillo, 31179 Murillo el Fruto",
    "ES15311380001010": "31138 Lakuntza, 31027 Arbizu",
    "ES15311570003010": "31157 Lodosa, 31223 Sartaguda",
    "ES15312200001010": "31220 Santacara, 31164 Mélida",
    "ES15312400001010": "31240 Urdiain, 31010 Alsasua",
    "ES15319080001010": "31908 Lekunberri, 31144 Larraun",
    "ES2440070001010": "44007 Alba, 44209 Santa Eulalia",
    "ES2441120001010": "44112 Fuentes Claras, 44056 Caminreal, 44232 Torrijo del Campo",
    "ES2442050002010": "44205 Samper de Calanda, 44122 Híjar, 44237 Urrea de Gaén",
    "ES8450010001010": "45001 Ajofrín, 45023 Burguillos de Toledo",
    "ES8450310001010": "45031 Camarena, 45015 Arcicóllar, 45032 Camarenilla",
    "ES8450470001010": "45047 Cedillo del Condado, 45127 Palomeque, 45199 El Viso de San Juan",
    "ES8450620001010": "45062 Escalonilla, 45036 Carmena",
    "ES8450640001010": "45064 Esquivias, 45176 Ugena, 45201 Yeles",
    "ES8450970001010": "45097 Mejorada, 45160 Segurilla",
    "ES8451100001010": "45110 Navalcán, 45130 Parrillas",
    "ES8451330001010": "45133 Polán, 45070 Guadamur",
    "ES8451470001010": "45147 Rielves, 45077 Huecas",
    "ES2500250001010": "50025 La Almunia de Doña Godina, 50024 Almonacid de la Sierra, 50026 Alpartir, 50068 Calatorao, 50225 Ricla",
    "ES2500530001010": "50053 Boquiñeni, 50147 Luceni",
    "ES2500550001010": "50055 Borja, 50006 Ainzón, 50156 Maleján",
    "ES2500570001010": "50057 Brea de Aragón, 50130 Jarque de Moncayo, 50126 Illueca, 50121 Gotor",
    "ES2501070001010": "50107 Figueruelas, 50204 Pedrola, 50064 Cabañas de Ebro, 50013 Alcalá de Ebro",
    "ES2501250001010": "50125 Ibdes, 50129 Jaraba",
    "ES2501900001010": "50190 Novallas, 50157 Malón",
    "ES2502350001010": "50235 San Mateo de Gállego, 50298 Zuera",
    "ES5350090003030": "35009 Gáldar, 35023 Santa María de Guía de Gran Canaria",
    "ES5380010800010": "38001 Adeje, 38006 Arona",
}
# Plant code -> INE code of the municipality it serves, where the code says another one (None: no way to tell). The plant is named after the municipality.
_CHC = "Aguas residuales: Confederación Hidrográfica del Cantábrico, {}, página actualizada en mayo de 2026 y consultada el 27-12-2026."
_PANTALEON = ["el colector que debe llevarlas a la depuradora de San Pantaleón", "seguía pendiente de ejecución", "en mayo de 2026, según la Confederación Hidrográfica del Cantábrico", _CHC.format("EDAR de San Pantaleón")]
_BASAURBE = ["la depuradora que las tratará (Basaurbe)", "aún no estaba en servicio", "en mayo de 2026, según la Confederación Hidrográfica del Cantábrico", _CHC.format("EDAR de Basaurbe")]
_MARKIJANA = ["la depuradora que las tratará (Markijana), terminada en 2025,", "aún no estaba en servicio", "en mayo de 2026, según la Confederación Hidrográfica del Cantábrico", _CHC.format("EDAR de Markijana")]
_ASON = "Aguas residuales: Boletín Oficial del Estado, BOE-A-2025-23399, de 19 de noviembre de 2025, consultado el 27-12-2026."
# Municipalities without a plant in the questionnaire that an official text of 2025 or 2026 says are still waiting for theirs: [before, in bold, after, credit] of the sentence, which says no more than its source (read on
# 27-12-2026). "está pendiente de ejecución el colector interceptor general Santoña-Laredo, el colector interceptor del Asón-Colindres-Ampuero..." (https://www.chcantabrico.es/gestion-cuencas/obras-hidraulicas/
# obras-hidraulicas-y-de-mejora-del-dph/actuaciones-en-proyecto/mejora-edar-san-pantaleon); "tratará los vertidos de los municipios de Llodio y Orozko", with 6 months of running still to come (.../actuaciones-en-ejecucion/
# edar-basaure), and "de Amurrio y Ayala", built in 2025 with its trial period on hold (.../edar-markijana); "Ampuero, Limpias y Santolaja [...] con diversos puntos de vertido existentes que no disponen de mecanismos de
# depuración" (BOE-A-2025-23399); "Rute no cuenta con ningún sistema de depuración de sus aguas" (Junta de Andalucía, 11-04-2025, https://www.juntadeandalucia.es/presidencia/portavoz/tierraymar/203670/obras/
# estaciondepuradora/aguasresiduales/rute/cordoba/ConsejeriadeAgricultura/Pesca/AguayDesarrolloRural). When a new questionnaire gives one of them a plant, or declares it without one, the build stops: take it out.
UNSERVED = {
    "39035": _PANTALEON, "39023": _PANTALEON,
    "01036": _BASAURBE, "48075": _BASAURBE,
    "01002": _MARKIJANA, "01010": _MARKIJANA,
    "39002": ["los vertidos de Ampuero y Santolaja", "no tenían depuración", "en noviembre de 2025, según el Boletín Oficial del Estado", _ASON],
    "39038": ["los vertidos de Limpias", "no tenían depuración", "en noviembre de 2025, según el Boletín Oficial del Estado", _ASON],
    "14058": ["el municipio", "no tenía ningún sistema de depuración", "en abril de 2025, según la Junta de Andalucía",
              "Aguas residuales: Junta de Andalucía, nota de 11-04-2025, consultada el 27-12-2026 (CC BY 3.0)."],
}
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
    "ES1410530002010E": "41903",    # El Cuervo de Sevilla (Lebrija)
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
    "ES1290040001011E": "29080",    # Bajo Guadalhorce, coded as Alfarnatejo and drawn in Málaga: it stands in Pizarra and serves Pizarra and Álora since 2019 and Coín since 2020 (coin.es; Revista Lugar de Encuentro, 22-03-2023)
    "ES13280790001018E": "28058", "ES13280790001019E": "28065",  # Arroyo Culebro, upper and lower: Fuenlabrada and Getafe among others, and not Madrid (Confederación Hidrográfica del Tajo, 18-10-2024)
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
    "ETAR de Los Gigantes": "Los Gigantes", "MONTE BOYAL (CASARRUBIOS DEL MONTE)": "Monte Boyal", "CASARES": "Casares",
}
# The plants of the Andalusian municipalities that share one, and the Basque ones that are not written well: there the line names all of them.
SHARED_NAMES = {
    "ALCARACEJOS-VILLANUEVA DEL DUQUE": "Alcaracejos-Villanueva del Duque", "ALGARROBO": "Algarrobo", "ALHAMA DE ALMERIA": "Alhama de Almería", "ALJARAFE III-B": "Aljarafe III-B",
    "ALMACHAR - EL BORGE": "Almáchar-El Borge", "ALMOGÍA": "Almogía", "ALMUÑECAR": "Almuñécar", "ARROYO DE LA MIEL": "Arroyo de la Miel", "ARROYO DE LA VIBORA": "Arroyo de la Víbora",
    "AYAMONTE": "Ayamonte", "AZNALCOLLAR": "Aznalcóllar", "BAJO GUADALHORCE": "Bajo Guadalhorce", "AÑORA-DOS TORRES": "Añora-Dos Torres", "BAEZA NUEVA": "Baeza", "BALERMA": "Balerma", "BEAS-TRIGUEROS-S.JUAN": "Beas-Trigueros-San Juan",
    "BUJALANCE-CAÑETE DE LAS TORRES": "Bujalance-Cañete de las Torres", "CABO DE GATA": "Cabo de Gata", "CADIZ-SAN FERNANDO": "Cádiz-San Fernando", "CALA DE MIJAS": "La Cala de Mijas",
    "CASTRO DEL RIO-ESPEJO": "Castro del Río-Espejo", "CHUCENA-ESCACENA-PATERNA-MANZANILLA": "Chucena-Escacena-Paterna-Manzanilla", "CONDADO DE HUELVA I": "Condado de Huelva I", "COPERO": "El Copero",
    "EDAR HUETOR TAJAR-VILLANUEVA DE MESIA": "Huétor Tájar-Villanueva Mesía", "EL BOBAR": "El Bobar", "EL CARPIO-PEDRO ABAD": "El Carpio-Pedro Abad", "EL ROMPIDO": "El Rompido", "EL RUBIO": "El Rubio",
    "ESTEPONA": "Estepona", "FUENGIROLA": "Fuengirola", "FUENTE DE PIEDRA II": "Fuente de Piedra II", "GARRUCHA-MOJACAR-TURRE": "Garrucha-Mojácar-Turre", "GIBRALEON": "Gibraleón", "GRANADA SUR": "Granada Sur",
    "GUADALHORCE": "Guadalhorce", "HUMILLADERO": "Humilladero", "LA ANTILLA": "La Antilla", "LA LINEA DE LA CONCEPCION": "La Línea de la Concepción", "LA RANILLA": "La Ranilla", "LOS ALCORES": "Los Alcores",
    "LOS VADOS (EDAR OESTE)": "Los Vados", "MACAEL": "Macael", "MANILVA": "Manilva", "MOTRIL-SALOBREÑA": "Motril-Salobreña", "NERVA-RIO TINTO-EL CAMPILLO": "Nerva-Riotinto-El Campillo",
    "PALOMARES": "Palomares del Río", "PRADOLLANO": "Pradollano", "PUENTE ESURI": "Puente Esuri", "PUNTA UMBRIA": "Punta Umbría", "RINCON DE LA VICTORIA": "Rincón de la Victoria", "ROQUETAS": "Roquetas de Mar",
    "RUS-LA YEDRA-CANENA": "Rus-La Yedra-Canena", "SAN ISIDRO-CAMPOHERMOSO": "San Isidro-Campohermoso", "SAN JOSE": "San José", "SOTOGRANDE-TORREGUADIARO": "Sotogrande-Torreguadiaro", "TIJOLA": "Tíjola",
    "UTRERA": "Utrera", "VELEZ-MALAGA": "Vélez-Málaga", "VILLABLANCA-SAN SILVESTRE": "Villablanca-San Silvestre", "VILLANUEVA DE LOS CASTILLEJOS-EL ALMENDRO": "Villanueva de los Castillejos-El Almendro",
    "VISO-VILLARALTO": "El Viso-Villaralto", "ZALAMEA LA REAL": "Zalamea la Real", "Villabuena de Alava": "Villabuena de Álava",
}
# The same for the rest of Spain (interim `pigss_aglomeraciones` and NOTICES).
REST_NAMES = {
    "GUATEN": "Guatén", "CONJUNTA AMBITE": "Ambite",
    "ABARAN": "Abarán", "AGREDA-OLVEGA": "Ágreda-Ólvega", "AJO": "Ajo", "ALCALA DE HENARES OESTE": "Alcalá de Henares Oeste",
    "ALCAZAR DE SAN JUAN-CAMPO DE CRIPTANA": "Alcázar de San Juan-Campo de Criptana", "ALGAIDA-MONTUIRI": "Algaida-Montuïri", "ARANDA DE DUERO": "Aranda de Duero", "ARANJUEZ": "Aranjuez",
    "ARAZURI": "Arazuri", "ARCHENA": "Archena", "ARGES - COBISA - LAYOS": "Argés-Cobisa-Layos", "ARROYO CULEBRO CUENCA BAJA": "Arroyo Culebro Cuenca Baja",
    "ARROYO CULEBRO CUENCA MEDIA ALTA": "Arroyo Culebro Cuenca Media-Alta", "ARROYO DE LA VEGA": "Arroyo de la Vega", "ARROYO DEL SOTO": "Arroyo del Soto", "ARROYO EL PLANTIO": "Arroyo del Plantío",
    "ARROYO QUIÑONES": "Arroyo Quiñones", "AVILA": "Ávila", "BAIÑA": "Baíña", "BAJO EBRO": "Bajo Ebro", "BAJO EGA": "Bajo Ega", "BAJO NALON": "Bajo Nalón",
    "BARGAS - CABAÑAS - OLIAS - MOCEJÓN - MAGAN - VILLASECA": "Bargas-Cabañas-Olías-Mocejón-Magán-Villaseca", "BATRES": "Batres", "BENIEL": "Beniel", "BIERZO BAJO": "Bierzo Bajo",
    "BINISSALEM": "Binissalem", "BLANCA": "Blanca", "BOADILLA": "Boadilla", "BURGOS": "Burgos", "BUSTARVIEJO": "Bustarviejo", "BUTARQUE": "Butarque", "CA'N BOSSA": "Can Bossa", "CALA D'OR": "Cala d'Or",
    "CALA FERRERA": "Cala Ferrera", "CALA GALDANA": "Cala Galdana", "CALA LLONGA": "Cala Llonga", "CALA TARIDA": "Cala Tarida", "CALAHORRA": "Calahorra", "CAMPUS SOMOSAGUAS": "Campus de Somosaguas",
    "CARTAGENA (CABEZO BEAZA)": "Cabezo Beaza", "CASAQUEMADA": "Casaquemada", "CIUDAD REAL-MIGUELTURRA": "Ciudad Real-Miguelturra", "CIUTADELLA NORTE": "Ciutadella Nord",
    "CIUTADELLA SUR": "Ciutadella Sud", "COBISA": "Cobisa", "CORVERA": "Corvera", "CUARTE DE HUERVA": "Cuarte de Huerva", "DON BENITO-VILLANUEVA DE LA SERENA": "Don Benito-Villanueva de la Serena",
    "EDAR DE LAS CALDAS": "Las Caldas", "EDAR DE NAVIA-COAÑA": "Navia-Coaña", "EDAR DE VILLABONA": "Villabona", "EIVISSA": "Eivissa", "EL CHAPARRAL": "El Chaparral", "EL ENDRINAL": "El Endrinal",
    "EL RAAL": "El Raal", "FRIERES": "Frieres", "FUENTE ALAMO": "Fuente Álamo", "GALAPAGAR-TORRELODONES": "Galapagar-Torrelodones", "GIJON OESTE": "Gijón Oeste", "GOLF": "Golf",
    "GUADARRAMA MEDIO": "Guadarrama Medio", "GUARENA - OLIVA DE MERIDA - CRISTINA": "Guareña-Oliva de Mérida-Cristina", "HERVAS-BANOS DE MONTEMAYOR-LA GARGANTA": "Hervás-Baños de Montemayor-La Garganta",
    "HOYARRASA": "Hoyarrasa", "HOYO DE MANZANARES": "Hoyo de Manzanares", "HÚMERA": "Húmera", "ILLESCAS-NUMANCIA DE LA SAGRA-YUNCOS": "Illescas-Numancia de la Sagra-Yuncos", "LA ALJORRA": "La Aljorra",
    "LA CHINA": "La China", "LA GAVIA": "La Gavia", "LA REGUERA": "La Reguera", "LAS MATAS-PEÑASCALES": "Las Matas-Peñascales", "LAS ROZAS": "Las Rozas", "LEON": "León", "LLUCMAYOR (S'ARENAL)": "S'Arenal",
    "LOGROÑO": "Logroño", "LOS ESCORIALES": "Los Escoriales", "MAHON-ES CASTELL": "Maó-Es Castell", "MAQUA": "Maqua", "MAR MENOR SUR": "Mar Menor Sur", "MECO": "Meco",
    "MIAJADAS-ESCURIAL": "Miajadas-Escurial", "MONTECLARO": "Monteclaro", "MONTIJO-PUEBLA CALZADA": "Montijo-Puebla de la Calzada", "MURCIA ESTE": "Murcia Este", "MURO": "Muro",
    "MURO-SANTA MARGALIDA": "Muro-Santa Margalida", "NAVALCARNERO": "Navalcarnero", "NAVALMORAL DE LA MATA": "Navalmoral de la Mata", "ONZONILLA": "Onzonilla", "PALENCIA": "Palencia",
    "PALMA II": "Palma II", "PICADAS": "Picadas", "PROVENCIO (EL)": "El Provencio", "QUIJANO": "Quijano", "REJAS": "Rejas", "RICAO": "Ricao", "RIOSEQUILLO": "Riosequillo",
    "ROLDAN-LO FERRO-BALSICAS": "Roldán-Lo Ferro-Balsicas", "SA RAPITA": "Sa Ràpita", "SALAMANCA": "Salamanca", "SAN CLEMENTE": "San Clemente", "SAN JAVIER": "San Javier", "SAN PANTALEON": "San Pantaleón",
    "SAN ROMÁN": "San Román", "SANT ANTONI-SANT JOSEP": "Sant Antoni-Sant Josep", "SANTA EULALIA": "Santa Eulària", "SANTANYI": "Santanyí", "SANTILLANA": "Santillana", "SEGOVIA": "Segovia",
    "SINEU": "Sineu", "SORIA": "Soria", "SOTO GUTIERREZ": "Soto Gutiérrez", "SUCINA": "Sucina", "SUESA": "Suesa", "SUR": "Sur", "SUR ORIENTAL": "Sur Oriental", "TAFALLA-OLITE": "Tafalla-Olite",
    "TALAYUELA": "Talayuela", "TOLEDO": "Toledo", "TORRE-PACHECO": "Torre-Pacheco", "TORREJÓN DE ARDOZ": "Torrejón de Ardoz", "TORREJÓN DEL REY - GALÁPAGOS": "Torrejón del Rey-Galápagos",
    "TUDELA": "Tudela", "TUI": "Tui", "UTEBO": "Utebo", "VALDEBEBAS": "Valdebebas", "VALLADOLID": "Valladolid", "VELILLA": "Velilla", "VERIN": "Verín", "VILLAPEREZ": "Villapérez",
    "VILLAVICIOSA DE ODON": "Villaviciosa de Odón", "VIVEROS DE LA VILLA": "Viveros de la Villa", "VUELTA OSTRERA": "Vuelta Ostrera", "ZAFRA-PUEBLA DE SANCHO PEREZ": "Zafra-Puebla de Sancho Pérez",
    "ZAMORA": "Zamora", "ZARAGOZA (LA ALMOZARA)": "La Almozara", "ZARAGOZA (LA CARTUJA)": "La Cartuja",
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
ANDALUSIAN_TOWN = {"18905": "GABIA GRANDE", "18911": "PURCHIL"}  # Las Gabias, Vegas del Genil
# Settlements that the BOJA puts in an agglomeration 49 and 58 km away, another valley and with other towns between: a wrong code of the list. [agglomeration, municipality]
BOJA_WRONG = {("ES1040130001010", "04022"), ("ES1180870004011", "18097")}  # Los Pinos (Bédar) in Almería; Urbanización Los Olivos (Huéneja) in Granada
# Basque municipalities that the description of an agglomeration names and whose centre, a point, falls outside its drawing. 1: the town itself or most of the municipality; 0: only other settlements.
# Read one by one on 23-12-2026. Of two of them the description is cut before their name: Ugao-Miraballes and Iurreta, whose streets (points 300 m around the centre) are inside.
BASQUE = {
    "ES16010590063010": {"01008": 0},                                         # Crispijana: Arratzua-Ubarrundia (Durana has other systems too)
    "ES16200190004010": {"20012": 1, "20057": 1, "20906": 1},                 # Gaikao: Arama, Mutiloa, Altzaga
    "ES16200690005010": {"20064": 1},                                         # Loiola: Pasaia
    "ES16200810003010": {"20027": 0},                                         # Basusta: Arroa Behea, in Zestoa
    "ES16480170006010": {"48041": 1, "48914": 1},                             # Lamiaran: Gautegiz Arteaga, Arratzu
    "ES16480200001010": {"48014": 1, "48065": 1},                             # Galindo: Barrika, Ugao-Miraballes
    "ES16480270001010": {"48001": 1, "48910": 1},                             # Arriandi: Abadiño, Iurreta
    "ES16480450004010": {"48042": 1, "48090": 1},                             # Güeñes: Gordexola, Balmaseda
    "ES16480570001010": {"48049": 0},                                         # Lekeitio: Kurtziaga-Arropain, in Ispaster
    "ES16480600105010": {"48915": 1},                                         # Markina: Ziortza-Bolibar
    "ES16480690103010": {"48035": 1, "48038": 1, "48053": 1, "48061": 1},     # Mungia: Fruiz, Gamiz-Fika, Laukiz, Maruri-Jatabe
    "ES16480710004010": {"48002": 0, "48913": 0},                             # Muskiz: part of Abanto y Ciérvana, La Arena and Kardeo in Zierbena
    "ES16480860000000": {"48037": 1},                                         # Sopuerta-Galdames: Galdames
}
# And the opposite. Murueta and Antzuola: inside the drawing, but the whole description does not name them. The valley of Arratia: the map of today joins it to Galindo, but the questionnaire of 2023 still
# had the plant of Bedia, that the map no longer has; which of the two served each town that year is not known (Bedia keeps its own).
BASQUE_OUT = {("ES16480170006010", "48908"), ("ES16200740007010", "20011"), *(("ES16480200001010", c) for c in ("48006", "48023", "48024", "48055", "48092", "48093", "48094"))}
# Plants of the questionnaire that ARGOS writes in another way -> its name there.
ARGOS_ROW = {"PINEDO 2_EDAR+ERA": "Pinedo 2. EDAR+ERA", "NULES - LA VILAVELLA": "Nules - La Vilavellaa"}
ARGOS_TOWN = {"Castellón de la Plana": "12040"}  # the only municipality that ARGOS does not write like the INE
# Rows that cannot be: Silla is ~40 km from Gandia and has its own; the camping is on the beach of Oliva, and Ador is inland (their distances were read one by one on 23-12-2026). [plant, municipality]
ARGOS_WRONG = {("Gandia - la Safor", "Silla"), ("Oliva (camping San Fernando)", "Ador")}
# Names of ARGOS that the page writes in another way (elsewhere, only " - " becomes "-").
ARGOS_NAMES = {
    "Alacanti Norte": "Alacantí Norte", "Benferri - Orihuela (la Murada)": "Benferri-La Murada", "Buñol (P.I. Llano de Buñol)": "polígono Llano de Buñol", "Camp de Turia I": "Camp de Túria I",
    "Camp de Turia II": "Camp de Túria II", "Denia - el Verger": "Dénia-El Verger", "Gandia - la Safor": "Gandia-La Safor", "L'Alcudia - Benimodo": "L'Alcúdia-Benimodo", "Lliber - Jalon": "Llíber-Xaló",
    "Llíria - P.I. Les Carrases": "polígono Les Carrases", "Nules - La Vilavellaa": "Nules-La Vilavella", "Onda - Betxí - Vila-Real - Alquerias": "Onda-Betxí-Vila-real-Alqueries",
    "Orihuela (Hurchillo)": "Hurchillo", "Orihuela (La Matanza)": "La Matanza", "Orihuela (Rincón de Bonanza)": "Rincón de Bonanza", "Orihuela (San Bartolomé)": "San Bartolomé", "Orihuela (Torremendo)": "Torremendo",
    "Orihuela - costa": "Orihuela Costa", "Pinedo 2. EDAR+ERA": "Pinedo 2", "Pobla de Farnals": "La Pobla de Farnals", "Quartell (P.I. La Foia)": "polígono La Foia", "Sistema Callosa del Segura": "Callosa de Segura",
    "Traiguera - la Jana": "Traiguera-La Jana", "Valencia (Perellonet)": "El Perellonet", "Valencia (el Palmar)": "El Palmar", "Valencia (el Saler)": "El Saler", "Vall d'Uixó": "La Vall d'Uixó",
}
CUT = 240  # characters: from here on the description of the source may be cut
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


def bare(name: str) -> str:
    """"GANGOSA (LA)" -> "la gangosa": the names of the BOJA and of the INE, comparable."""
    return fold(re.sub(r"^(.+?)(?:, (EL|LA|LOS|LAS)| \((EL|LA|LOS|LAS)\))$", lambda m: f"{m[2] or m[3]} {m[1]}", name.strip(), flags=re.I))


def served_boja(items: list, names: dict[str, str]) -> dict:
    """Like `served_by`, from the items of `boja_aglomeraciones` (it carries no name of the plant). A municipality gets its town where the settlement with its name, or ANDALUSIAN_TOWN, is."""
    out, town = {}, {}
    for code, _, towns in items:
        where = {}
        for c, places in towns.items():
            if c not in names:
                raise ValueError(f"depuradoras_municipios.json: {c}, in {code}, is not a municipality")
            if (code, c) in BOJA_WRONG:
                continue
            where[c] = bare(ANDALUSIAN_TOWN.get(c, names[c])) in {bare(p) for p in places}
            town[c] = town.get(c, False) or where[c]
        out[join_key(code)] = ([], where)
    for key, (_, where) in out.items():
        lost = [names[c] for c in where if not town[c] and len(where) > 1]
        if lost:
            raise ValueError(f"depuradoras_municipios.json: no settlement of the BOJA is called like {lost}: name their town (ANDALUSIAN_TOWN)")
    return out


def served_ura(items: list, names: dict[str, str], plants: dict) -> dict:
    """Like `served_by`, from the items of `ura_aglomeraciones` with one of the `plants`: the municipalities whose centre is in each agglomeration, but BASQUE_OUT, and those of BASQUE."""
    out = {}
    for code, _, text, centres in items:
        if join_key(code) not in plants:
            continue
        where = {c: True for c in centres if c in names and (code, c) not in BASQUE_OUT}
        for c in where:
            if len(text) < CUT and c != owner(code + "E") and not any(fold(p).split()[0] in fold(text) for p in names[c].split("/")):
                raise ValueError(f"depuradoras_municipios.json: the description of {code} does not name {names[c]}, whose centre is inside: read it and decide (BASQUE_OUT)")
        where.update({c: bool(v) for c, v in BASQUE.get(code, {}).items()})
        out[join_key(code)] = ([], where)
    return out


def served_pigss(items: list, names: dict[str, str]) -> dict:
    """Like `served_by`, from the items of `pigss_aglomeraciones` (the rest of Spain, and ADDED) or of `augas_galicia`, and NOTICES and NAMED."""
    twice = {join_key(c) for c, _ in items} & {join_key(c) for c in (*NOTICES, *NAMED)}
    if twice:
        raise ValueError(f"depuradoras_municipios.json: {sorted(twice)} have an official source now: take them out of NOTICES or NAMED")
    added = {join_key(c): rows(t) for c, t in ADDED.items()}
    items = [[code, [*towns, *added.get(join_key(code), [])]] for code, towns in items]
    items += [[c, rows(t)] for c, t in {**NAMED, **NOTICES}.items() if t[:5] in names]
    for code, towns in items:
        if len({c for c, *_ in towns}) != len(towns):
            raise ValueError(f"depuradoras_municipios.json: {code} names a municipality twice: take it out of ADDED")
        for c, name, _ in towns:
            if name not in (names.get(c), *names.get(c, "").split(" / ")) and (c, name) != ("07064", "Es Castell"):
                raise ValueError(f"depuradoras_municipios.json: {c}, in {code}, is {names.get(c)!r} and not {name!r}")
    return {join_key(code): ([], {c: not part for c, _, part in towns}) for code, towns in items}


def plain_name(name: str) -> str:
    """The name of a plant, comparable between the questionnaire ("ALZIRA - CARCAIXENT") and ARGOS: without articles, prepositions nor "EDAR"."""
    return " ".join(w for w in fold(re.sub(r"\bE\.?D\.?A\.?R\.?(?=\W|$)", "", name, flags=re.I)).split() if w not in ("de", "del", "la", "el", "els", "les", "los", "las", "l", "d", "y", "i"))


def served_argos(items: list, names: dict[str, str], plants: list) -> dict:
    """Like `served_by`, from the items of `argos_depuradoras`: every Valencian plant of the questionnaire has its row, found by its name and its municipality. ARGOS does not say when a plant serves only a part."""
    index = {fold(article_first(p)): c for c, n in names.items() if c[:2] in VALENCIAN for p in n.split("/")}

    def ine(town: str) -> str:
        c = ARGOS_TOWN.get(town) or index.get(fold(article_first(town)))
        if c is None:
            raise ValueError(f"depuradoras_municipios.json: {town!r}, of ARGOS, is not a Valencian municipality (add it to ARGOS_TOWN)")
        return c

    rows: dict[str, list] = {}
    for name, place, served in items:
        served = [s for s in served if (name, s) not in ARGOS_WRONG]
        rows.setdefault(plain_name(name), []).append((name, {ine(place), *map(ine, served)}, [ine(s) for s in served]))
    out = {}
    for i in plants:
        c = owner(i[0])
        if not c or c[:2] not in VALENCIAN:
            continue
        found = [r for r in rows.get(plain_name(ARGOS_ROW.get(i[1], i[1])), []) if c in r[1]]
        if len(found) != 1:
            raise ValueError(f"depuradoras_municipios.json: {len(found)} rows of ARGOS for {i[0]} {i[1]!r} (add it to ARGOS_ROW)")
        name = found[0][0]
        out[join_key(i[0])] = ([ARGOS_NAMES.get(name, name.replace(" - ", "-"))], {s: True for s in found[0][2]})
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


def declared(rows: list) -> set[str]:
    """The municipalities whose town was declared without a treatment plant (not only a village of theirs)."""
    out = set()
    for r in rows:
        if r[4] is None and r[0] not in SERVED | BLANK and r[0] not in PLACES and r[0] not in VILLAGES:
            out |= {owner(r[0]), *(x for x in ALSO.get(r[0], []) if isinstance(x, str))}
    return out


def who_serves(payload: dict, known: dict[str, str], aca: dict | None = None, boja: dict | None = None, ura: dict | None = None, argos: dict | None = None,
               pigss: dict | None = None, augas: dict | None = None) -> tuple[dict, set[str]]:
    """({agglomeration: (names of its systems, {INE code: the plant serves its town})}, the municipalities of a sheet of Cataluña), from every source that says whom a plant serves."""
    sheets = served_by(aca["items"], known) if aca else {}
    catalan = {c for s in sheets.values() for c in s[1]}
    dry = declared(payload["no_plant"])
    plants = {join_key(i[0]): owner(i[0]) for i in payload["items"]}
    for key, (names, where) in {**(served_boja(boja["items"], known) if boja else {}), **(served_ura(ura["items"], known, plants) if ura else {}),
                                 **(served_argos(argos["items"], known, payload["items"]) if argos else {}), **(served_pigss([*pigss["items"], *(i for i in (augas or {"items": []})["items"] if i[0] not in {c for c, _ in pigss["items"]})], known) if pigss else {})}.items():
        if plants.get(key):  # None: a plant that stays out
            sheets[key] = (names, {plants[key]: True, **{c: v for c, v in where.items() if c == plants[key] or c not in dry}})
    return sheets, catalan


def towns_of(items: list, sheets: dict) -> dict[str, list]:
    """{plant code: the INE codes it serves, with "*" those it serves only in part}, for the label of the map: those of its sheet, or the municipality of its code."""
    out = {}
    for i in items:
        where = sheets[join_key(i[0])][1] if join_key(i[0]) in sheets else {owner(i[0]): True} if owner(i[0]) else {}
        out[i[0]] = [c if town else c + "*" for c, town in where.items()]
    return out


def build_doc(payload: dict, known: dict[str, str], aca: dict | None = None, boja: dict | None = None, ura: dict | None = None, argos: dict | None = None,
              pigss: dict | None = None, augas: dict | None = None, write=None) -> dict:
    """`known`: INE code -> name of the municipalities. {code: {t: [primary, secondary, stricter], b?: plants with a poor performance, w?: their names when there are more plants, x?: plants without the data}},
    {code: {s}} for those declared without a plant (without_plant), or {code: {u}} for those that still wait for theirs (UNSERVED); v?: the villages without one of a municipality that has plants. With `aca`, `boja`, `ura`, `argos`, `augas` (Galicia) or `pigss` (the rest of Spain), a municipality
    served by a plant that carries another one's code also has n: the names of all its plants, and p: 1 when none of them serves the town itself, only other settlements of the municipality.
    `write(code, name)`: how the map writes the name of a plant, for those without one here; the municipality in brackets after it goes out, since the line has its own brackets."""
    sheets, catalan = who_serves(payload, known, aca, boja, ura, argos, pigss, augas)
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
        guest = any(owner(i[0]) != c for i in plants)  # a plant with the code of another municipality: only where a regional source says so
        name = {i[0]: "/".join(sheets.get(join_key(i[0]), ([],))[0]) or NAMES.get(i[1]) or (SHARED_NAMES.get(i[1]) or REST_NAMES.get(i[1]) or (i[1] if c[:2] in BASQUE_COUNTRY else re.sub(r" \([^()]*\)$", "", write(i[0], i[1])) if write else None) if guest else None) for i in plants}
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
            if None in row["n"]:
                raise ValueError(f"depuradoras_municipios.json: a plant of {c} has no name (add it to SHARED_NAMES or REST_NAMES): {[i[1] for i in plants]}")
            if not any(sheets[join_key(i[0])][1][c] if join_key(i[0]) in sheets else True for i in plants):
                row["p"] = 1
        out[c] = row
    none, villages = without_plant(payload["no_plant"], known, set(out), catalan)
    for c, v in villages.items():
        out[c]["v"] = v
    out.update(none)
    twice = sorted(set(UNSERVED) & set(out))
    if twice:
        raise ValueError(f"depuradoras_municipios.json: the sources say now who treats the waste water of {twice}, or that nobody does: take them out of UNSERVED")
    out.update({c: {"u": u} for c, u in UNSERVED.items() if c in known})
    out = {c: out[c] for c in sorted(out)}
    meta = {"attribution": ATTRIBUTION, "license": LICENSE, "source": SOURCE, "plants": len(counted), "bad": sum(i[8] is True for i in counted)}
    if aca:
        meta["aca"] = ACA.format(date="-".join(reversed(aca["date"].split("-"))))
    if boja:
        meta["boja"] = BOJA
    if ura:
        meta["ura"] = URA.format(date="-".join(reversed(ura["date"].split("-"))))
    if argos:
        meta["argos"] = ARGOS.format(year=argos["year"], date="-".join(reversed(argos["date"].split("-"))))
    if pigss:
        meta["pigss"], meta["canarias"] = PIGSS, CANARIAS
    if augas:
        meta["augas"] = AUGAS
    return {"meta": meta, "year": payload["year"], "at": STATE[payload["year"]], "municipios": out}


def load() -> tuple:
    """The arguments of `build_doc` and `who_serves`: the questionnaire, the names of the municipalities and the sources of whom each plant serves."""
    mapa = json.loads((WEB_DATA / "mapa_municipios.json").read_text(encoding="utf-8"))
    return (load_interim_payload("miterd_edar")["data"], {r[0]: r[1] for r in mapa["munis"]["rows"]}, *(load_interim_payload(s)["data"] for s in REQUIRES[1:-1]))


def build() -> None:
    from .depuradoras_nombres import writer  # it imports this module

    doc = build_doc(*load(), writer())
    write_web("depuradoras_municipios.json", doc)
    rows = [r for r in doc["municipios"].values() if "t" in r]
    print(f"    depuradoras_municipios: {len(rows)} municipalities, {doc['meta']['plants']} plants, {doc['meta']['bad']} with a poor performance declared; {sum('n' in r for r in rows)} served by a "
          f"neighbour's plant ({sum('p' in r for r in rows)} only in part); {sum('s' in r for r in doc['municipios'].values())} without a plant, {sum('u' in r for r in doc['municipios'].values())} waiting for theirs and {sum('v' in r for r in rows)} with a village without one")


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
    wait = {c: r for c, r in (doc.get("municipios") or {}).items() if "u" in r}
    rows = {c: r for c, r in (doc.get("municipios") or {}).items() if c not in none and c not in wait}
    bad = [c for c, r in rows.items() if c not in known or len(r.get("t") or []) != 3 or sum(r["t"]) < 1 or r.get("b", 0) + r.get("x", 0) > sum(r["t"])
           or ("w" in r) != (r.get("b", 0) > 0 and sum(r["t"]) > 1) or len(r.get("w") or []) not in (0, r.get("b", 0))
           or ("n" in r and (len(r["n"]) != sum(r["t"]) or not all(r["n"]) or len(set(r["n"])) != len(r["n"]))) or ("p" in r and "n" not in r)
           or ("v" in r and not (r["v"] and all(isinstance(p, str) and p for p in r["v"])))]
    line(len(rows) > 1800 and not bad, f"depuradoras_municipios.json: {len(rows)} municipalities with a plant, each a known INE code and coherent counts (bad: {bad[:3]})")
    odd = [c for c, r in none.items() if c not in known or set(r) != {"s"} or not (r["s"] == 1 or (isinstance(r["s"], list) and r["s"] and all(isinstance(p, str) and p for p in r["s"])))]
    line(len(none) > 100 and not odd, f"depuradoras_municipios.json: {len(none)} municipalities declared without a plant, each a known INE code without plants (bad: {odd[:3]})")
    line(set(wait) == set(UNSERVED) and all(c in known and set(r) == {"u"} and len(r["u"]) == 4 and all(isinstance(x, str) and x for x in r["u"]) for c, r in wait.items()), f"depuradoras_municipios.json: {len(wait)} municipalities still wait for their plant, each with its sentence and its credit")
    lost = sum(v is None for v in OWNER.values())
    meta = doc.get("meta") or {}
    n, b = meta.get("plants"), meta.get("bad")
    line(sum(sum(r["t"]) for r in rows.values()) >= (n or 0) > 0 and all(w in meta.get(k, "") for k, w in (("aca", "Agència Catalana de l'Aigua"), ("boja", "Junta de Andalucía"), ("ura", "Agencia Vasca del Agua"), ("argos", "ARGOS"), ("pigss", "confederaciones hidrográficas"), ("augas", "Augas de Galicia"), ("canarias", "Gobierno de Canarias"))),
         "depuradoras_municipios.json: every plant is in a municipality and the seven sources of who shares a plant are credited")
    undrawn = plants["meta"].get("sin_posicion") or []  # the map leaves them out; the municipalities do not
    line(n == len(plants["items"]) + len(undrawn) - lost and b == sum(i[8] is True for i in plants["items"]) + sum(i[2] is True for i in undrawn), f"depuradoras_municipios.json: {n} plants and {b} with a poor performance, those of depuradoras.json but {lost}")
    line(doc.get("year") == plants["meta"]["year"] and doc.get("at") == STATE.get(doc.get("year")) and (doc.get("meta") or {}).get("attribution") == plants["meta"]["attribution"], "depuradoras_municipios.json: year and credit of depuradoras.json")
    line(size <= MAX_BYTES, f"depuradoras_municipios.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    return out
