# Validador de cargas masivas para Shopify

Proyecto final de Análisis de datos, Opción B (automatización de actividad laboral).

La herramienta lee la plantilla de carga de Shopify (hoja *Productos Mirna*) o un catálogo de proveedor (Excel, CSV o PDF). Después **valida** con 5 familias de reglas, **estandariza** solo lo seguro (con bitácora antes/después), **calcula precios** con parámetros editables, **concilia** contra la plantilla y **exporta** un Excel listo para importar, junto con un reporte de incidencias.

## Ejecutar

```bash
pip install -r requirements.txt          # Python 3.11+
streamlit run app.py                     # la app
python -m pytest -q tests                # 41 pruebas
```

## Publicar en Streamlit Community Cloud (flujo Colab → GitHub → Streamlit)

1. Sube **la carpeta completa** a tu repo de GitHub. `app.py`, `core/` y `requirements.txt` deben quedar en la raíz: la app importa `core/` y Streamlit Cloud instala `requirements.txt`. Si solo subes `app.py`, la app falla con `ModuleNotFoundError: core`.
2. En https://share.streamlit.io → *Create app* → elige el repo, branch `main` y *Main file path* `app.py`. En *Advanced settings* usa Python 3.11 o 3.12.
3. Cada *push* al repo actualiza la app.

**Colab:** abre `notebooks/proyecto_final_automatizacion.ipynb` y cambia `REPO_PROYECTO` en la primera celda por la URL de tu repo. La sección 10 trae una celda opcional para hacer *push* desde Colab con un token, y otra para probar la app con un túnel antes de subirla.

## Estructura

```
app.py                 interfaz Streamlit (solo UI)
core/
  config.py            columnas, valores permitidos, typos y SUPUESTOS editables
  loader.py            lectura con pandas (Excel multi-hoja, CSV, detección plantilla/proveedor)
  pdf_extract.py       PDF de proveedor -> DataFrame por coordenadas (opcional, pdfplumber)
  validators.py        5 familias de reglas (duplicados, vacíos, precios, formato, catálogo)
  standardizer.py      estandarización segura + bitácora
  pricing.py           costo × TC × factor × (1+IVA), vista previa, factor por Vendor
  supplier.py          mapeo, conversión, conciliación por SKU, pendientes
  pipeline.py          orquestación (la usan la app y la notebook)
  charts.py, report.py gráficas y descargas (Excel 4 hojas, CSV)
tests/                 pytest con los archivos reales y escenarios sintéticos
notebooks/             notebook ejecutada con texto explicativo
docs/                  Word de resumen, bitácora de prompts, gráficas
data/                  plantilla, PDF de FYNE y su conversión a Excel
tools/                 scripts que generan la notebook, el Word y las gráficas
```

## Supuestos (editables en la barra lateral)

| Supuesto | Valor por defecto | Nota |
|---|---|---|
| Tipo de cambio USD→MXN | 19.704 | El Excel solo identifica TC × factor = 39.408 (FYNE). Reemplázalo con el TC real. |
| Factor de margen | 2.00 | 19.704 × 2.00 × 1.16 = 45.71328 reproduce los precios de FYNE. |
| IVA | 16 % | |
| Tolerancia del factor | ±2 % | |
| Revisión manual | 30 s por fila | Para estimar el ahorro de tiempo. |

Los datos de `data/` provienen de https://github.com/Joseeduardoacgarcia/BASE-DATOS-PROYECTO y del PDF de FYNE (noviembre 2026).
