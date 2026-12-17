# Privacidad

Direccion publica de la web: https://hispania.dev (la direccion anterior, https://0xdaniellopez.github.io/spain-strategy-map/, sigue funcionando).

## Visitas

La web cuenta las páginas vistas con tres contadores. Ninguno pone cookies:

- Contador propio (script `/_m/v1.js`, servido desde hispania.dev): la página, el sitio del que vienes (solo su nombre), país, sistema, navegador, tipo de dispositivo, tamaño de pantalla, idioma, red (número de sistema autónomo), el asistente de IA que te envió si viene de uno, y si la página se leyó con atención (tiempo en pantalla, un gesto o un clic a otra página). No guarda tu dirección IP ni ningún identificador de visitante.
- Umami (`s.tweetfeed.live`, alojado por el autor): página, sitio de procedencia, país, sistema, navegador, dispositivo, pantalla e idioma.
- Cloudflare Web Analytics: página, sitio de procedencia y tiempos de carga.

## Qué publica este repositorio

- Solo agregados: códigos (INE, provincia, comunidad), nombres de organismos públicos y números.
- Cifras de delitos conocidos por municipio, provincia y comunidad (Ministerio del Interior).
- Recuentos de disposiciones del BOJA por año, sección y organismo emisor.
- Víctimas mortales del terrorismo (listado de indemnizados del Ministerio del Interior) solo como recuentos por municipio del acto y por año: nunca nombres ni detalle por atentado; los municipios con menos de 5 se agrupan como "1-4".
- Contratación menor de la Junta de Andalucía agregada por provincia y órgano de contratación: número de contratos, euros sin IVA, ofertas únicas y tramos de importe.

## Qué no publica nunca

- Nombres, NIF, DNI o NIE de personas físicas ni de autónomos.
- Adjudicatarios, licitadores, títulos, descripciones o textos de anuncios.
- Datos de contacto, direcciones de personas ni filas individuales de contratos.
- Nombres, edades ni detalle por atentado (fecha, lugar y número) de víctimas del terrorismo.
- Los ficheros descargados en bruto: viven en `data/raw/` y `data/interim/`, que Git ignora.

Los emisores del BOJA que no parecen un organismo público se agrupan como "Otros emisores", sin nombre. El pipeline
comprueba la estructura de cada fichero de salida antes de escribirlo y rechaza claves de persona (también nombre, name, edad, age y víctima en terrorismo.json) y patrones de
DNI, NIE o NIF. Los tests usan solo datos inventados.

## Qué piden las páginas a otros servidores

- La página Satélite (`satelite.html`) pide las imágenes de la ortofoto directamente a los servidores del Instituto Geográfico
  Nacional (`www.ign.es`). Como con cualquier imagen, el IGN recibe la dirección IP del navegador y la zona del mapa que se mira.
  Esta web no le manda nada más.
- La página Flota del Estado (`flota.html`) pide los vuelos al relé de la web (`spain-strategy-map-live.daniel-l-pez.workers.dev`, ruta `/flota`), como `directo.html`, y cada 5 minutos mientras está visible. El relé solo lee su almacén; no recibe nada tuyo salvo lo que lleva cualquier petición (tu dirección IP). La página solo muestra aeronaves y organismos: ni personas, ni pasajeros, ni nombres.

## Buzón de sugerencias

- Las páginas con pie tienen un botón para mandar una sugerencia (idea, error u otro). No hace falta cuenta.
- Se guarda: el texto, el tipo, la página desde la que se envía, el idioma, la fecha y, si lo escribes, un enlace opcional.
- No se guarda: ni la dirección IP, ni el email, ni cookies. Tampoco se pide ningún dato personal; no escribas ninguno en el texto.
- Cloudflare Turnstile comprueba que quien envía no es un robot. Recibe lo que recibe cualquier petición web (también tu dirección IP) y el sitio no la guarda.
- Nada se publica sin revisión: las sugerencias solo las lee quien mantiene el proyecto.
- Cada sugerencia se borra a los 90 días: un proceso diario del Worker del buzón borra las más antiguas. Las copias de seguridad de la base de datos (Cloudflare D1) guardan hasta 30 días más.
- Las páginas `ciudad.html` y `terrorismo.html` no tienen buzón.

## Cómo pedir una retirada

1. Abre el Buzón de sugerencias (enlace al final de las páginas con pie, o del menú lateral en Mapa y Satélite) y elige «Algo está mal».
2. Indica la página, el fichero o la fila donde lo has visto.
3. No escribas el dato personal en el mensaje: basta con señalar dónde está.

El Buzón es la única vía de contacto y de aviso de errores de esta web.

Lo revisaré y, si procede, lo retiraré del repositorio y de su historial.
