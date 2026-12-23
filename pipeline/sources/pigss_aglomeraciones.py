"""Which municipalities share a waste water treatment plant in the rest of Spain: the inventories of urban agglomerations that must have a plan for rainwater (PIGSS, Royal Decree 665/2023).

One official resolution (PDF) per river basin authority, all linked from a page of the MITECO. Their tables give the code of the agglomeration, that of the questionnaire of Directive 91/271/EEC, so they join
with the plants of `miterd_edar`, and the column "Municipios asociados". They only cover agglomerations of 10,000 population equivalent or more and some others, and describe 2024 (Baleares, 2026).

TABLE is that column, read twice on 23-12-2026: by the position of the words (`pdftotext -tsv`) and by eye from the image of each page; both readings agree. Only the rows with a municipality that the code
does not say, with the INE code and the official name of each one; "(parcial)" where the resolution says that only a part goes there, or names settlements and not the town (Renuncio, in Villalbilla de Burgos;
housing estates of Zaragoza). `process` checks that each code and each name are still in the PDF: the resolutions are reviewed every five years, and a person reads the new one.

Not used: Galicia-Costa (its table names no municipalities), Júcar and Guadalquivir (nothing that the regional sources do not say), and those of Cataluña and the Basque Country, which have a better source.
Left out: Cabezuela del Valle in the plant of Hervás (Tajo). It is in the next valley, over a pass of 1,430 m, and the questionnaire calls that plant "Hervás-Baños de Montemayor-La Garganta".
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata

from ..core.source import Source, SourceInfo

PAGE = "https://www.miteco.gob.es/es/agua/temas/concesiones-y-autorizaciones/vertidos-de-aguas-residuales/vertido-desbordamiento-sistema-saneamiento-dss/informacion-publica-inventarios-aglomeraciones-urbanas-que-deben-elaborar-panes-integrales-gestion-sistema-saneamiento-episodios-lluvia.html"
# Basin -> who signs the resolution, its date, the PDF.
PDFS = {
    "tajo": ("Confederación Hidrográfica del Tajo", "2024-10-18",
        "https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/concesiones-y-autorizaciones/vdss/resoluciones-del-inventario/CH%20TAJO%20%20RESOLUCI%C3%93N%20Inventario%20AAUU%20PIGSS.pdf"),
    "ebro": ("Confederación Hidrográfica del Ebro", "2024-09-19",
        "https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/concesiones-y-autorizaciones/vdss/resoluciones-del-inventario/CH%20EBRO%202024-09-19%20RESOLUCI%C3%93N%20Inventario%20AAUU%20PIGSS.pdf"),
    "cantabrico_occ": ("Confederación Hidrográfica del Cantábrico (occidental)", "2024-10-08",
        "https://www.chcantabrico.es/documents/20143/1113584/Resoluci%C3%B3n_Inventario_PIGSS_CHCOcc.pdf/709dfa63-988d-bffa-3cd4-60a7798b7210?t=1728927166410"),
    "duero": ("Confederación Hidrográfica del Duero", "2024-09-19",
        "https://www.chduero.es/documents/20126/2695738/Resoluci%C3%B3n+Inventario+Aglomeraciones+Urbanas+elaboraci%C3%B3n+PIGSS+ambito+CHD.pdf/565811fc-796a-e515-341c-71891cb2c866?t=1726746057833"),
    "minosil": ("Confederación Hidrográfica del Miño-Sil", "2024-09-24",
        "https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/concesiones-y-autorizaciones/vdss/resoluciones-del-inventario/CH%20MI%C3%91O-SIL%202024-09-24%20RESOLUCI%C3%93N%20Inventario%20AAUU%20PIGSS.pdf"),
    "guadiana": ("Confederación Hidrográfica del Guadiana", "2024-09-20",
        "https://www.chguadiana.es/sites/default/files/2024-09/240920%20RESOLUCI%C3%93N%20Inventario%20AAUU%20que%20deben%20elaborar%20los%20PIGSS%20CHG.pdf"),
    "segura": ("Confederación Hidrográfica del Segura", "2024-10-01",
        "https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/concesiones-y-autorizaciones/vdss/resoluciones-del-inventario/CH%20SEGURA%20%20RESOLUCI%C3%93N%20AAUU%20que%20deben%20elaborar%20PIGSS%20.pdf"),
    "baleares": ("Govern de les Illes Balears, Direcció General de Recursos Hídrics", "2026-03-10",
        "https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/concesiones-y-autorizaciones/vdss/distrito-de-cuenca-fluvial-de-catalu%C3%B1a/4%202026-03-10%20Islas%20Baleares%20Resoluci%C3%B3n%20Inventario%20AAUU%20PIGSS%20BOIB%2014-03-2026.pdf"),
}
TABLE = {
    "tajo": {
        "ES13280050001012": "28005 Alcalá de Henares, 28083 Meco, 28032 Camarma de Esteruelas",
        "ES13280130002010": "28013 Aranjuez, 45123 Ontígola",
        "ES13280400001010": "28040 Ciempozuelos, 28161 Valdemoro, 28132 San Martín de la Vega",
        "ES13280470001010": "28047 Collado Villalba, 28046 Collado Mediano, 28061 Galapagar (parcial), 28068 Guadarrama (parcial), 28054 El Escorial, 28010 Alpedrete, 28090 Moralzarzal, 28093 Navacerrada",
        "ES13280540004010": "28054 El Escorial, 28131 San Lorenzo de El Escorial",
        "ES13280610008010": "28061 Galapagar, 28152 Torrelodones, 28072 Hoyo de Manzanares",
        "ES13280790001019": "28065 Getafe, 28113 Pinto, 28106 Parla (parcial), 28058 Fuenlabrada (parcial)",
        "ES13281760006010": "28176 Villanueva de la Cañada, 28026 Brunete, 28127 Las Rozas de Madrid, 28177 Villanueva del Pardillo",
        "ES13280680002010": "28068 Guadarrama, 28087 Los Molinos, 28038 Cercedilla",
        "ES8450810001010": "45119 Numancia de la Sagra, 45081 Illescas, 45205 Yuncos",
        "ES13280790001011": "28079 Madrid, 28065 Getafe",
        "ES13280790001013": "28079 Madrid, 28065 Getafe",
        "ES13280790001016": "28079 Madrid, 28006 Alcobendas",
        "ES13281230007010": "28123 Rivas-Vaciamadrid, 28079 Madrid",
        "ES13280800022010": "28080 Majadahonda, 28127 Las Rozas de Madrid",
        "ES13280820001010": "28082 Manzanares el Real, 28144 Soto del Real, 28023 El Boalo, 28018 Becerril de la Sierra, 28090 Moralzarzal (parcial)",
        "ES13280920001010": "28092 Móstoles, 28007 Alcorcón (parcial)",
        "ES13280920001011": "28092 Móstoles, 28007 Alcorcón, 28058 Fuenlabrada",
        "ES13280960003010": "28017 Batres, 28004 El Álamo, 28015 Arroyomolinos, 28089 Moraleja de Enmedio, 28096 Navalcarnero, 28092 Móstoles (parcial)",
        "ES13280790001018": "28058 Fuenlabrada, 28113 Pinto, 28073 Humanes de Madrid, 28074 Leganés, 28106 Parla, 28065 Getafe (parcial)",
        "ES13281300002010": "28130 San Fernando de Henares, 28049 Coslada, 28002 Ajalvir, 28053 Daganzo de Arriba, 28104 Paracuellos de Jarama",
        "ES13281340005010": "28134 San Sebastián de los Reyes, 28006 Alcobendas",
        "ES13281340005011": "28134 San Sebastián de los Reyes, 28006 Alcobendas",
        "ES8451680001030": "45168 Toledo, 45070 Guadamur",
        "ES13281480001010": "28130 San Fernando de Henares, 28148 Torrejón de Ardoz",
        "ES13281670001010": "28167 Velilla de San Antonio, 28075 Loeches, 28084 Mejorada del Campo",
        "ES8450160001010": "45016 Argés, 45083 Layos, 45052 Cobisa",
        "ES8450190001010": "45102 Mocejón, 45196 Villaseca de la Sagra, 45088 Magán, 45122 Olías del Rey, 45019 Bargas, 45025 Cabañas de la Sagra",
        "ES13280220001010": "28022 Boadilla del Monte, 28007 Alcorcón, 28115 Pozuelo de Alarcón",
        "ES13280280001010": "28028 Bustarviejo, 28158 Valdemanco",
        "ES13280620003010": "28062 Garganta de los Montes, 28034 Canencia, 28063 Gargantilla del Lozoya y Pinilla de Buitrago",
        "ES11100960001010": "10078 La Garganta, 10096 Hervás, 10024 Baños de Montemayor",
        "ES13281270002010": "28127 Las Rozas de Madrid, 28152 Torrelodones",
        "ES13281330004010": "28133 San Martín de Valdeiglesias, 28109 Pelayos de la Presa",
        "ES11101800010010": "10180 Talayuela, 10131 Navalmoral de la Mata",
        "ES8192800002010": "19280 Torrejón del Rey, 19126 Galápagos",
        "ES13281810001010": "28181 Villaviciosa de Odón, 28092 Móstoles (parcial)",
    },
    "ebro": {
        "ES17260360001010": "26018 Arnedo, 26120 Quel, 26021 Autol, 26036 Calahorra",
        "ES17260890002010": "26089 Logroño, 26006 Alberite, 26005 Albelda de Iregua, 26084 Lardero, 26103 Nalda, 26144 Sorzano, 26165 Viguera, 26168 Villamediana de Iregua",
        "ES15311930001010": "31201 Pamplona, 31016 Ansoáin, 31901 Barañáin, 31905 Beriáin, 31903 Berriozar, 31060 Burlada, 31122 Huarte, 31906 Orkoien, 31258 Villava, 31907 Zizur Mayor, 31023 Aranguren, 31902 Berrioplano, 31076 Cizur, 31086 Valle de Egüés, 31098 Esteribar, 31101 Ezcabarte, 31109 Galar, 31131 Iza, 31088 Noáin (Valle de Elorz), 31193 Cendea de Olza",
        "ES15312150001010": "31215 San Adrián, 31015 Andosilla, 31066 Cárcar",
        "ES15312320001010": "31232 Tudela, 31176 Murchante, 31068 Cascante, 31106 Fontellas",
        "ES15312080001010": "31108 Fustiñana, 31062 Cabanillas, 31208 Ribaforada, 31057 Buñuel, 31006 Ablitas",
        "ES2502720001010": "50272 Utebo, 50132 La Joyosa, 50209 Pinseque, 50247 Sobradiel, 50262 Torres de Berrellén, 50297 Zaragoza (parcial)",
        "ES2502970002010": "50297 Zaragoza, 50903 Villamayor de Gállego, 50219 La Puebla de Alfindén, 50203 Pastriz",
        "ES2500890001010": "50167 Mezalocha, 50181 Muel, 50180 Mozota, 50056 Botorrita, 50163 María de Huerva, 50066 Cadrete, 50089 Cuarte de Huerva, 50297 Zaragoza (parcial)",
        "ES15311910001010": "31227 Tafalla, 31191 Olite",
        "ES7420040001010": "42004 Ágreda, 42134 Ólvega",
    },
    "cantabrico_occ": {
        "ES3330441901011": "33044 Oviedo, 33035 Llanera, 33066 Siero, 33042 Noreña, 33040 Nava, 33065 Sariego",
        "ES6390750005010": "39075 Santander, 39073 Santa Cruz de Bezana, 39052 Piélagos, 39016 Camargo, 39008 El Astillero, 39099 Villaescusa",
        "ES3330242402020": "33024 Gijón, 33014 Carreño",
        "ES3330040101010": "33004 Avilés, 33020 Corvera de Asturias, 33025 Gozón, 33030 Illas, 33016 Castrillón",
        "ES6390850005010": "39085 Suances, 39044 Miengo, 39054 Polanco, 39076 Santillana del Mar, 39060 Reocín, 39087 Torrelavega, 39018 Cartes, 39025 Los Corrales de Buelna, 39069 San Felices de Buelna",
        "ES3330310512010": "33031 Langreo, 33060 San Martín del Rey Aurelio, 33032 Laviana, 33067 Sobrescobio, 33015 Caso",
        "ES3330370101010": "33037 Mieres, 33033 Lena, 33002 Aller",
        "ES6390520009010": "39052 Piélagos, 39056 Puente Viesgo, 39019 Castañeda, 39074 Santa María de Cayón, 39026 Corvera de Toranzo, 39078 Santiurde de Toranzo",
        "ES6390060001010": "39006 Arnuero, 39011 Bareyo, 39043 Meruelo, 39031 Hazas de Cesto, 39084 Solórzano, 39029 Escalante, 39005 Argoños, 39047 Noja, 39079 Santoña",
        "ES3330690411010": "33069 Soto del Barco, 33039 Muros de Nalón, 33051 Pravia, 33059 Salas",
        "ES6390610007010": "39061 Ribamontán al Mar, 39062 Ribamontán al Monte, 39040 Marina de Cudeyo, 39042 Medio Cudeyo, 39028 Entrambasaguas",
        "ES3330410301010": "33041 Navia, 33018 Coaña",
        "ES3330120202010": "33045 Parres, 33012 Cangas de Onís, 33049 Piloña, 33040 Nava",
        "ES3330442501013": "33044 Oviedo, 33057 Ribera de Arriba",
    },
    "duero": {
        "ES7050190003010": "05019 Ávila, 05061 La Colilla",
        "ES7090590001010": "09059 Burgos, 09906 Merindad de Río Ubierna, 09907 Alfoz de Quintanadueñas, 09301 Quintanilla Vivar, 09439 Villalbilla de Burgos, 09326 Rubena, 09372 Sotragero, 09434 Villagonzalo Pedernales",
        "ES7240890002010": "24089 León, 24142 San Andrés del Rabanedo, 24222 Villaquilambre, 24162 Santovenia de la Valdoncina, 24105 Onzonilla, 24163 Sariegos, 24189 Valverde de la Virgen, 24227 Villaturiel",
        "ES7341200001010": "34120 Palencia, 34225 Villamuriel de Cerrato, 34217 Villalobón",
        "ES7372740002010": "37274 Salamanca, 37294 Santa Marta de Tormes, 37085 Carbajosa de la Sagrada, 37067 Cabrerizos, 37207 Moriscos, 37092 Castellanos de Moriscos, 37278 San Cristóbal de la Cuesta, 37202 Monterrubio de Armuña, 37185 Castellanos de Villiquera, 37362 Villares de la Reina, 37354 Villamayor, 37117 Doñinos de Salamanca, 37023 Aldeatejada, 37192 Miranda de Azán, 37087 Carrascal de Barregas, 37032 Arapiles",
        "ES7401940006010": "40194 Segovia, 40112 La Lastrilla, 40906 San Cristóbal de Segovia",
        "ES7421730004010": "42173 Soria, 42149 Los Rábanos",
        "ES7471860005010": "47186 Valladolid, 47010 Arroyo de la Encomienda, 47076 Laguna de Duero, 47052 Cistérniga, 47161 Simancas, 47231 Zaratán",
        "ES7492750002010": "49275 Zamora, 49095 La Hiniesta, 49178 Roales",
        "ES7090180002010": "09018 Aranda de Duero, 09085 Castrillo de la Vega, 09438 Villalba de Duero, 09141 Fuentespina",
        "ES12320851401010": "32085 Verín, 32050 Monterrei, 32021 Castrelo do Val",
    },
    "minosil": {
        "ES12360551201010": "36039 O Porriño, 36033 Mos, 36049 Salceda de Caselas, 36055 Tui",
        "ES7240380004010": "24034 Camponaraya, 24038 Carracedelo, 24115 Ponferrada, 24064 Cubillos del Sil, 24030 Cacabelos",
    },
    "guadiana": {
        "ES8130050002010": "13005 Alcázar de San Juan, 13028 Campo de Criptana",
        "ES8130340002010": "13034 Ciudad Real, 13056 Miguelturra, 13064 Poblete",
        "ES11061530005010": "06044 Don Benito, 06153 Villanueva de la Serena",
        "ES11061030001010": "06088 Montijo, 06103 Puebla de la Calzada",
        "ES11061580005010": "06158 Zafra, 06108 Puebla de Sancho Pérez",
        "ES8161900002010": "16190 San Clemente, 16171 El Provencio",
        "ES11060600003010": "06060 Guareña, 06094 Oliva de Mérida, 06041 Cristina",
        "ES11101210003010": "10121 Miajadas, 10073 Escurial",
    },
    "segura": {
        "ES14300161912010": "30035 San Javier, 30016 Cartagena",
        "ES14300090003010": "30009 Archena, 30031 Ojós, 30034 Ricote, 30040 Ulea, 30042 Villanueva del Río Segura",
        "ES14300020001010": "30002 Abarán, 30011 Blanca",
        "ES14300100002010": "30010 Beniel, 30030 Murcia",
        "ES14300160301010": "30016 Cartagena, 30030 Murcia",
        "ES14300210902010": "30021 Fuente Álamo de Murcia, 30030 Murcia",
        "ES14300370013010": "30037 Torre-Pacheco, 30016 Cartagena",
        "ES14300370002011": "30037 Torre-Pacheco, 30030 Murcia",
    },
    "baleares": {
        "ES4070400012010": "07020 Esporles, 07036 Marratxí, 07010 Bunyola, 07040 Palma",
        "ES4070260001010": "07026 Eivissa, 07046 Sant Antoni de Portmany, 07054 Santa Eulària des Riu",
        "ES4070460002010": "07046 Sant Antoni de Portmany, 07048 Sant Josep de sa Talaia",
        "ES4070320010010": "07032 Maó, 07064 Es Castell",
        "ES4070550001010": "07039 Muro, 07055 Santa Margalida",
        "ES4070080002010": "07008 Binissalem, 07047 Sencelles",
        "ES4070600001010": "07901 Ariany, 07060 Sineu, 07041 Petra, 07035 Maria de la Salut",
        "ES4070230002010": "07023 Ferreries, 07015 Ciutadella de Menorca",
        "ES4070220011010": "07022 Felanitx, 07057 Santanyí",
        "ES4070130004010": "07013 Campos, 07031 Llucmajor",
        "ES4070040001010": "07004 Algaida, 07038 Montuïri",
    },
}
# What a resolution writes in another way: code of the agglomeration (the questionnaire's) or of the municipality -> as printed. The plant of Cala Ferrera carries there the code of Cala Galdana.
PRINTED = {"ES2500890001010": "ES25008900001010", "ES4070220011010": "ES4070230002010", "31086": "Egües", "31088": "Noáin", "39076": "Santllana del Mar"}


def squeeze(text: str) -> str:
    """Only letters and digits, without accents: the PDF of Baleares breaks its words in pieces."""
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c)))


def rows(table: str) -> list:
    """"28061 Galapagar (parcial), 28005 Alcalá de Henares" -> [["28061", "Galapagar", 1], ["28005", "Alcalá de Henares", 0]]."""
    out = []
    for item in table.split(", "):
        m = re.fullmatch(r"(\d{5}) (.+?)( \(parcial\))?", item)
        if not m:
            raise ValueError(f"pigss_aglomeraciones: cannot read {item!r}")
        out.append([m[1], m[2], int(bool(m[3]))])
    return out


def missing(items: list, text: str) -> list:
    """What `items` says and the text of the PDF does not: codes, and municipalities by the longest word of their name."""
    flat = squeeze(text)
    out = [code for code, _ in items if squeeze(PRINTED.get(code, code)) not in flat]
    return out + [f"{ine} {name}" for _, towns in items for ine, name, _ in towns if squeeze(PRINTED.get(ine) or max(re.split(r"[ -]", name), key=len)) not in flat]


class PigssAglomeraciones(Source):
    info = SourceInfo(
        id="pigss_aglomeraciones",
        title="Inventarios de aglomeraciones urbanas que deben elaborar planes integrales de gestión del sistema de saneamiento (2024; Illes Balears, 2026)",
        publisher="Confederaciones hidrográficas del Tajo, Ebro, Cantábrico, Duero, Miño-Sil, Guadiana y Segura, y Govern de les Illes Balears (publicados por el MITECO)",
        homepage=PAGE,
        license="Resoluciones oficiales (art. 13 de la Ley de Propiedad Intelectual); el aviso legal del MITECO permite reutilizarlas citando la fuente",
        description="Municipios que comparten depuradora en cada aglomeración urbana de 10.000 habitantes equivalentes o más, con el código de la Directiva 91/271/CEE.",
        used_for=["Ficha del municipio (Servicios y cuentas): qué depuradoras sirven a los municipios del resto de España (depuradoras_municipios.json)"],
    )

    def fetch(self, force=False):
        for basin, (_, _, url) in PDFS.items():
            self.download(url, f"{basin}.pdf", force=force, expect_binary=True)

    def process(self):
        if not shutil.which("pdftotext"):
            raise RuntimeError("pdftotext (poppler-utils) is required")
        items = []
        for basin in PDFS:
            part = [[code, rows(t)] for code, t in TABLE[basin].items()]
            lost = missing(part, subprocess.run(["pdftotext", str(self.raw_dir / f"{basin}.pdf"), "-"], capture_output=True, text=True, check=True).stdout)
            if lost:
                raise ValueError(f"pigss_aglomeraciones: {basin}.pdf no longer says {lost}: read the new resolution")
            items += part
        print(f"    {len(items)} agglomerations of several municipalities, {len({t[0] for i in items for t in i[1]})} municipalities")
        return {"vintage": "2024 (Illes Balears, 2026)", "_files": [f"{b}.pdf" for b in PDFS], "date": max(d for _, d, _ in PDFS.values()), "items": sorted(items)}
