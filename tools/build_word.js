// Genera docs/Resumen_Proyecto_Final.docx  (node tools/build_word.js)
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, ShadingType, ImageRun, LevelFormat, Footer, PageNumber, BorderStyle, PageBreak,
} = require("docx");

const ROOT = path.join(__dirname, "..");
const FONT = "Calibri";
const W = 9360; // ancho útil carta con márgenes de 1"

const p = (text, opts = {}) => new Paragraph({
  spacing: { after: 120, line: 276 }, alignment: opts.align,
  children: (Array.isArray(text) ? text : [text]).map(t => typeof t === "string" ? new TextRun(t) : t),
});
const b = (t) => new TextRun({ text: t, bold: true });
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const bullet = (parts) => new Paragraph({ numbering: { reference: "bul", level: 0 }, spacing: { after: 60, line: 276 },
  children: (Array.isArray(parts) ? parts : [parts]).map(t => typeof t === "string" ? new TextRun(t) : t) });
let numInstance = 1;
const restart = () => { numInstance += 1; return null; };
const num = (parts) => new Paragraph({ numbering: { reference: "num", level: 0, instance: numInstance }, spacing: { after: 60, line: 276 },
  children: (Array.isArray(parts) ? parts : [parts]).map(t => typeof t === "string" ? new TextRun(t) : t) });
const caption = (t) => new Paragraph({ spacing: { after: 200 }, alignment: AlignmentType.CENTER,
  children: [new TextRun({ text: t, italics: true, size: 18, color: "555555" })] });

function img(file, wIn) {
  const buf = fs.readFileSync(path.join(ROOT, "docs", "img", file));
  // dimensiones reales del PNG
  const wpx = buf.readUInt32BE(16), hpx = buf.readUInt32BE(20);
  const w = Math.round(wIn * 96), h = Math.round(w * hpx / wpx);
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 },
    children: [new ImageRun({ type: "png", data: buf, transformation: { width: w, height: h } })] });
}

const border = { style: BorderStyle.SINGLE, size: 4, color: "BFBFBF" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(header, rows, widths) {
  const total = widths.reduce((a, c) => a + c, 0);
  const cell = (t, i, isH) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: isH ? { fill: "1F3B5C", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [new Paragraph({ children: [new TextRun({ text: String(t), bold: isH, color: isH ? "FFFFFF" : undefined, size: 19 })] })],
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: header.map((t, i) => cell(t, i, true)) }),
      ...rows.map(r => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, false)) }))],
  });
}
const gap = () => new Paragraph({ spacing: { after: 120 }, children: [] });

// ------------------------------------------------------------------ contenido
const children = [
  new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun("Automatización de la revisión de cargas masivas a Shopify")] }),
  p([new TextRun({ text: "Proyecto final · Análisis de datos · Opción B: automatización de actividad laboral", color: "555555" })]),
  p([new TextRun({ text: "Entregables: notebook ejecutada, repositorio git, aplicación Streamlit y este resumen.", color: "555555" })]),

  // 1
  h1("1. Resumen ejecutivo y problema"),
  p("La empresa sube sus productos de audio y video a Shopify con una plantilla de Excel (hoja «Productos Mirna»). Los catálogos de proveedor llegan en PDF o Excel, se capturan a mano y se revisan a ojo antes de importarlos. El resultado son duplicados, campos vacíos, precios mal calculados y formatos inconsistentes que llegan a la tienda."),
  p("Se construyó una herramienta en Python (pandas + Streamlit) que lee la plantilla o el catálogo del proveedor, aplica 5 familias de reglas, estandariza solo lo que es seguro (con bitácora antes/después), calcula precios con parámetros editables y entrega un Excel listo para importar junto con un reporte de incidencias."),
  table(["Indicador (archivo real, 1,517 filas)", "Resultado"], [
    ["Incidencias detectadas y localizadas por fila de Excel", "2,284 (315 críticas, 1,276 advertencias, 693 info)"],
    ["Correcciones de formato aplicadas automáticamente", "477, cada una con valor antes y después"],
    ["Advertencias tras estandarizar", "1,276 → 915 (−28 %)"],
    ["Tiempo de revisión", "≈ 12.6 h manuales (supuesto: 30 s/fila) → 1.5 s medidos"],
    ["Catálogo FYNE (88 SKUs): críticas tras la conversión", "245 sin conciliar → 3 con conciliación"],
    ["Fórmula de precio vs Shopify (FYNE)", "reproduce los 88 precios con 0.00 % de diferencia"],
  ], [5200, 4160]),
  gap(),
  p([b("Decisión que habilita: "), "revisar la carga en minutos con una lista priorizada (primero lo crítico), en lugar de recorrer el archivo completo, y corregir de raíz los errores sistemáticos que hoy se repiten en cada carga."]),

  // 2
  h1("2. Fuentes de datos y preparación"),
  h2("2.1 Fuentes"),
  bullet([b("Plantilla Shopify "), "(GitHub, «Productos Rocketerías.xlsx»): hoja «Productos Mirna» con 1,517 filas × 37 columnas, 530 productos (Handles) y 576 variantes, más las hojas de referencia «Tipos» (605 combinaciones), «Categorias» (1,768 rutas con GID de Shopify) y «Unidades de medida» (17)."]),
  bullet([b("Catálogo FYNE "), "(PDF de noviembre 2026, 2 páginas): 88 SKUs con SKU, Artículo, UnidadCompra, Fabricante, GrupoArticulos, Moneda, Costo y PÚBLICO."]),
  h2("2.2 Preparación y su impacto"),
  bullet([b("Lectura con dtype=object: "), "pandas no «arregla» los datos al leerlos, así que un precio guardado como texto se puede detectar."]),
  bullet([b("Número de fila original (_fila): "), "cada incidencia se puede ubicar directamente en el Excel que abre el equipo."]),
  bullet([b("Hoja de unidades sin encabezado: "), "su primera celda («PIEZA») es una unidad válida. Una lectura ingenua la habría tratado como nombre de columna y habría marcado 1,185 filas como unidad inválida."]),
  bullet([b("PDF por coordenadas: "), "los encabezados del PDF están encimados y algunas celdas vienen pegadas («(Sold in Pairs)PZA»). Al extraer el texto por líneas se perdían columnas, así que se asigna cada carácter a su columna según su posición x."]),
  bullet([b("CSV robusto: "), "se prueban varias codificaciones (UTF-8, Windows-1252, Latin-1) y se detecta el separador. Las celdas con solo espacios se tratan como vacías y las columnas faltantes generan un aviso en lugar de un error."]),
  h2("2.3 Hallazgos y anomalías (verificados ejecutando código)"),
  table(["Anomalía", "Dato real"], [
    ["Filas sin Handle (llave del MERGE)", "140, todas de CLARUS (filas de imagen huérfanas)"],
    ["Filas completamente idénticas", "115 copias"],
    ["Status / Published Scope inconsistentes", "Draft 16 vs DRAFT 11 · global 14, web 2"],
    ["Nombres de opción inconsistentes", "COLOR/Color, MEDIDAS/Medidas/MEDIDA (88 celdas)"],
    ["Precios con más de 2 decimales", "241 (y 16 costos)"],
    ["Precio = costo", "5 variantes de MKSOUND (el brief decía 6); además 2 con factor 1.02 y 1.16"],
    ["Variantes sin costo o sin precio", "filas 82, 708 y 830"],
    ["Variantes repetidas (mismas opciones)", "4 (KLH, RDM Splitter, XRT1.1K y XRT2.1K L/R)"],
    ["Tipo › Subtipo inexistente en «Tipos»", "22 filas"],
    ["GID distinto al de su categoría", "413: 405 apuntan a la categoría padre y 8 están vacíos"],
    ["Handles con espacios, mayúsculas o símbolos", "254 productos (p. ej. «ip-1015hsa(gy)», «M40T Black»)"],
    ["Mismo Handle con títulos distintos", "34 productos (p. ej. «b-station2» contiene «KioscTouch2»)"],
    ["Catálogo FYNE", "«Premiun», «isoFlare/Isoflare», guiones –/-, «(Pair)» vs «(Sold in Pairs)», un grupo «Artículos» en lugar de «Bocina», KIT pegado al título en la plantilla"],
  ], [3900, 5460]),

  // 3
  h1("3. Solución técnica"),
  p("La lógica vive en un núcleo modular que no depende de la interfaz. La app de Streamlit y la notebook importan exactamente los mismos módulos, así que lo que se demuestra en clase es lo mismo que se usa en el trabajo."),
  table(["Módulo", "Responsabilidad"], [
    ["core/config.py", "columnas de la plantilla, valores permitidos, diccionario de typos y SUPUESTOS editables"],
    ["core/loader.py · pdf_extract.py", "obtención tabular: Excel con varias hojas, CSV y PDF; detección plantilla vs proveedor"],
    ["core/validators.py", "5 familias de reglas con severidad, detalle y sugerencia; nunca modifica datos"],
    ["core/standardizer.py", "estandarización segura con bitácora antes/después"],
    ["core/pricing.py", "fórmula de precio, vista previa, factor efectivo por Vendor y recálculo opcional"],
    ["core/supplier.py", "mapeo de columnas por sinónimos, conversión, conciliación por SKU y pendientes"],
    ["core/charts.py · report.py", "gráficas y Excel/CSV de salida"],
    ["app.py", "interfaz Streamlit (barra lateral, KPIs, 6–7 pestañas, descargas)"],
  ], [3000, 6360]),
  gap(),
  h2("3.1 Reglas de validación"),
  bullet([b("Duplicados: "), "SKU repetido, misma variante (Handle + opciones), imagen repetida en el producto, fila idéntica y mismo Handle con títulos distintos. Un Handle repetido por sí solo no cuenta como duplicado."]),
  bullet([b("Campos vacíos: "), "Handle y Command en toda fila; datos de producto en su primera fila; SKU, precio y costo en las variantes; Body HTML, imagen y peso como advertencia o info."]),
  bullet([b("Precios: "), "no numérico, texto, cero o negativo, más de 2 decimales, precio ≤ costo, factor contra la fórmula (tolerancia configurable, ±2 % por defecto) y factor fuera del habitual del Vendor."]),
  bullet([b("Formato: "), "Status/Scope/Command, nombres de opción, unidad autorizada, URL, GID, peso, HTML, espacios y Handle."]),
  bullet([b("Catálogo: "), "Tipo › Subtipo 1 › Subtipo 2 contra «Tipos»; Categoría › Subcategorías contra «Categorias» y verificación de que el GID corresponda (nivel padre = advertencia; otra categoría = crítico)."]),
  h2("3.2 Precio"),
  p("variant price = costo (USD) × tipo de cambio × factor × (1 + IVA), redondeado a 2 decimales. Los tres parámetros se capturan en la barra lateral. Al verificar contra Shopify se encontró que el archivo solo identifica el producto TC × factor × 1.16 = 45.71328 para FYNE (TC × factor = 39.408), no cada parámetro por separado. Los valores por defecto (TC 19.704 × factor 2.00) reproducen ese número exactamente, pero son un supuesto que debe reemplazarse con el tipo de cambio real."),
  h2("3.3 Conversión de catálogos de proveedor"),
  p("El archivo se identifica como catálogo por coincidencia de columnas. El mapeo se sugiere con sinónimos y el usuario puede corregirlo. La unidad PZA se convierte en PIEZA, y si el título dice «Pair» o «Sold in Pairs» la unidad es PAR. Si el SKU ya existe, se reutiliza su Handle, porque el MERGE usa el Handle como llave y un slug nuevo crearía duplicados. Los campos que el catálogo no trae se completan desde la plantilla cuando el SKU existe; lo que sigue vacío queda como lista de pendientes."),

  // 4
  h1("4. Resultados y visualizaciones"),
  img("reglas.png", 5.6),
  caption("Figura 1. Incidencias por regla y severidad, después de estandarizar."),
  p("Las tres reglas más grandes son sistemáticas: 405 GIDs de nivel padre, 400 variantes cuyo Vendor usa un factor distinto a la fórmula global y 254 Handles con formato no estándar. Cada una se corrige con una sola decisión, no fila por fila. Las críticas se concentran en las filas huérfanas de CLARUS (140 sin Handle, 115 copias)."),
  img("antes_despues.png", 6.0),
  caption("Figura 2. Incidencias por familia antes y después de estandarizar."),
  p("La estandarización elimina el 39 % de las incidencias de Precios (redondeo a centavos) y el 37 % de las de Formato. Duplicados, vacíos y jerarquía no cambian a propósito: corregirlos requiere decisión humana, y la herramienta los entrega como lista de trabajo con sugerencia."),
  img("factor.png", 6.0),
  caption("Figura 3. Factor precio (MXN) / costo (USD) por variante, con la banda permitida (±2 %)."),
  p("Solo FYNE y McINTOSH caen en la banda de la fórmula. Cada Vendor tiene un factor propio y constante (CLARUS 53.65, VELODYNE 52.05, KLH y MKSOUND 48.55, INTER M 42.57), lo que indica una política de precios por marca y no errores de captura. Las anomalías reales son las 7 variantes con factor menor a 10, que se venderían prácticamente sin margen, y WiiM (39.41 = 45.71 / 1.16), que parece capturado sin IVA."),
  img("vendor.png", 5.2),
  caption("Figura 4. Porcentaje de filas con incidencias críticas o advertencias por Vendor."),
  h2("4.1 Ahorro de tiempo y de errores"),
  bullet([b("Tiempo: "), "con el supuesto editable de 30 s de revisión por fila, el archivo de 1,517 filas toma unas 12.6 h a ojo; la herramienta lo procesa en 1.5 s medidos. El catálogo FYNE (88 filas) se convierte, concilia y valida en una sola pasada."]),
  bullet([b("Errores: "), "2,284 incidencias quedan localizadas por fila con sugerencia. 477 se corrigen solas con bitácora. Las filas sin incidencias pasan de 28.9 % a 31.1 %, y a 41.7 % si además se recalculan precios y se normalizan Handles (opciones que están apagadas por defecto por su riesgo)."]),
  bullet([b("Validación cruzada: "), "costo del PDF × 45.71328 = precio de Shopify en los 88 SKUs de FYNE; los 88 SKUs existen en la plantilla y su costo coincide."]),
  h2("4.2 Interpretación de negocio"),
  num("Corregir primero el dinero: 7 variantes de MKSOUND con precio ≈ costo y WiiM aparentemente sin IVA."),
  num("Limpiar las 140 filas huérfanas de CLARUS antes de la próxima carga: sin Handle, el MERGE no sabe a qué producto pertenecen."),
  num("Reemplazar los 405 GIDs de nivel padre por el GID de su subcategoría (la herramienta ya trae el correcto como sugerencia)."),
  num("Documentar el factor efectivo de cada Vendor como política, para que la regla de precio deje de depender de un solo factor global."),

  // 5
  h1("5. Uso responsable de IA: bitácora de prompts"),
  p("Se usó un asistente de IA (Claude) como apoyo de ingeniería de datos. Ningún número del proyecto se aceptó sin ejecutarlo contra los archivos reales. La tabla resume los prompts y decisiones principales, el ajuste que hubo que hacer y cómo se verificó."),
  table(["Prompt / decisión", "Ajuste o corrección", "Cómo se verificó"], [
    ["Brief completo: «lee los 3 archivos y resúmeme hallazgos antes de programar; no inventes datos»", "El PDF de FYNE no estaba disponible; el brief decía 6 variantes con precio = costo y el código encontró 5", "Perfilado con pandas sobre el Excel real; las filas exactas quedan en las pruebas (712, 717, 719, 720, 722)"],
    ["Envío del PDF de FYNE", "La extracción por texto mezclaba columnas, perdía la unidad en «(Sold in Pairs)PZA» y confundía KIT con el título → se cambió a extracción por coordenadas x", "Posición x de cada palabra (KIT y PZA en x≈326.6); conciliación 88/88 SKUs y costos"],
    ["«Confirma que la fórmula reproduce los precios; no inventes TC ni factor»", "El archivo solo identifica TC × factor (39.408); se dejó 19.704 × 2.00 como supuesto marcado y editable", "Precio calculado = precio Shopify en los 88 SKUs de FYNE (dif. 0.00 %)"],
    ["Regla de duplicado de SKU", "Primera versión: 825 «SKU repetidos» falsos (pandas 3 convierte None en NaN)", "Contradecía el perfilado (0 SKUs duplicados) → corregida y cubierta con prueba"],
    ["Regla de factor esperado", "Con un solo factor global, ~400 variantes de otros Vendors salían como error", "Se reclasificó a Info y se agregó la regla «fuera del habitual del Vendor» (detecta LCR750 y movie-all-in)"],
    ["GID que no corresponde", "413 casos; 405 eran la categoría padre, no otra categoría", "Se separó en Advertencia (nivel padre) y Crítico (otra categoría), con prueba sintética"],
    ["Hoja «Unidades de medida»", "Sin encabezado: «PIEZA» se leía como nombre de columna", "Prueba: PIEZA ∈ unidades y 17 unidades leídas"],
    ["Conversión de proveedor", "El Handle como slug habría creado 88 productos duplicados", "Reutilizar el Handle por SKU y completar desde plantilla: críticas 245 → 3"],
    ["Conclusiones de la notebook", "La IA escribió «3,109 incidencias»", "Se contrastó con la salida ejecutada (2,284) y se corrigió"],
    ["Histograma del factor", "Los 7 valores ≈ 1 aplastaban la escala", "Revisión visual del PNG; atípicos resumidos en un recuadro"],
  ], [2900, 3460, 3000]),
  gap(),
  p([b("Criterio aplicado: "), "la IA propone, el código verifica. Cada afirmación sobre los datos sale de una ejecución, y 41 pruebas automáticas (pytest) cubren cada familia de reglas, la estandarización, el precio, la conversión del proveedor y los reportes."]),

  // 6
  h1("6. Conclusiones, riesgos y siguientes pasos"),
  h2("Conclusiones"),
  bullet("La revisión deja de depender de la vista: cada problema queda localizado por fila, con severidad y sugerencia, en segundos."),
  bullet("Solo se automatiza lo seguro. Lo que exige criterio (duplicados, vacíos, precios) se entrega como lista priorizada."),
  bullet("La fórmula de precio quedó verificada con dos fuentes independientes para FYNE. Para los demás Vendors se documentó su factor efectivo en lugar de inventar parámetros."),
  h2("Riesgos"),
  bullet("El tipo de cambio y el factor por defecto son supuestos: si no se capturan los reales, el recálculo de precios no debe activarse."),
  bullet("Normalizar Handles de productos existentes crea duplicados en Shopify; por eso está apagado por defecto."),
  bullet("Con MERGE, una celda vacía en una columna presente podría borrar el valor en Shopify según la herramienta de importación; conviene probar primero con pocos productos."),
  bullet("El extractor de PDF está calibrado al formato de FYNE; otro proveedor con otro diseño puede requerir exportar a Excel."),
  bullet("Estimar el ahorro en 30 s por fila es un supuesto; conviene medirlo con el equipo."),
  h2("Siguientes pasos"),
  restart(),
  num("Capturar el tipo de cambio real y el factor de cada Vendor (tabla editable en la app)."),
  num("Corregir en origen las 7 variantes sin margen, WiiM sin IVA y las filas huérfanas de CLARUS."),
  num("Publicar la app (Streamlit Community Cloud) y usarla como paso obligatorio antes de cada importación."),
  num("Agregar plantillas de mapeo guardadas por proveedor y un historial de incidencias por carga."),
];

const doc = new Document({
  creator: "Proyecto final", title: "Automatización de la revisión de cargas masivas a Shopify",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", run: { font: FONT, size: 40, bold: true, color: "1F3B5C" },
        paragraph: { spacing: { before: 0, after: 120 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: "1F3B5C" },
        paragraph: { spacing: { before: 320, after: 120 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 25, bold: true, color: "2F5D8A" },
        paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: ["Página ", PageNumber.CURRENT, " de ", PageNumber.TOTAL_PAGES], size: 18, color: "777777" })] })] }) },
    children: children.filter(Boolean),
  }],
});

Packer.toBuffer(doc).then(buf => {
  const out = path.join(ROOT, "docs", "Resumen_Proyecto_Final.docx");
  fs.writeFileSync(out, buf);
  console.log("OK", out);
});
