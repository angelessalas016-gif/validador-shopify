# Bitácora de prompts y decisiones (uso responsable de IA)

Regla del proyecto: la IA propone y el código verifica. Ningún número sobre los datos se aceptó sin ejecutarlo.

| # | Prompt / decisión | Salida de la IA y ajuste | Cómo se verificó |
|---|---|---|---|
| 1 | Brief completo de la Opción B: "lee los 3 archivos y resúmeme hallazgos antes de programar; no inventes datos" | Resumen de hallazgos. Solo estaba el Excel; el PDF de FYNE faltaba. El brief decía 6 variantes con precio = costo y el código encontró 5 | Perfilado con pandas; filas exactas 712, 717, 719, 720 y 722 fijadas en `tests/test_validators.py` |
| 2 | "Aquí tienes FYNE" (PDF) | La extracción por texto mezclaba columnas: encabezados encimados, `(Sold in Pairs)PZA` pegado y `KIT` leído como parte del título. Se cambió a extracción por coordenadas x | Posición x de PZA/KIT (≈326.6, la misma columna); 88/88 SKUs conciliados |
| 3 | "Confirma que la fórmula reproduce los precios; no inventes TC ni factor" | El archivo solo identifica TC × factor × 1.16 = 45.71328. Default 19.704 × 2.00 marcado como SUPUESTO | 88/88 precios FYNE reproducidos (dif. 0.00 %), también con el costo del PDF |
| 4 | Regla "SKU repetido" | Primera versión: 825 falsos positivos (pandas 3 convierte `None` en `NaN` dentro de `.map`) | Contradecía el perfilado (0 SKUs repetidos) → corregido y con prueba |
| 5 | Regla "factor esperado" con un solo factor global | ~400 variantes de otros Vendors salían como error | Se reclasificó a Info y se agregó la regla "fuera del habitual del Vendor" (detecta LCR750 y movie-all-in) |
| 6 | GID que no corresponde (413) | 405 apuntan a la categoría padre, no a otra categoría | Se separó en Advertencia (padre) y Crítico (otra); prueba sintética con `co-1` |
| 7 | Hoja "Unidades de medida" | No tiene encabezado: "PIEZA" se leía como nombre de columna | Prueba: PIEZA ∈ unidades, 17 unidades |
| 8 | Conversión de proveedor: Handle = slug del título | Habría creado 88 productos duplicados con MERGE | Reutilizar el Handle por SKU y completar desde la plantilla: críticas 245 → 3 |
| 9 | Conclusiones de la notebook | La IA escribió "3,109 incidencias" | Contrastado con la salida ejecutada: 2,284 → corregido |
| 10 | Histograma del factor | 7 valores ≈ 1 aplastaban la escala | Revisión visual del PNG; atípicos en un recuadro |
| 11 | Pruebas de la app | Streamlit no estaba instalado en el entorno de desarrollo | `app.py` se probó con un simulador de la API (5 escenarios); el arranque real queda pendiente en Colab |
