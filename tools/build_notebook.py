"""Genera notebooks/proyecto_final_automatizacion.ipynb (fuente). Ejecutar luego run_notebook.py."""
import json, sys

cells = []
def md(s): cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})
def code(s): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md(r"""
# Proyecto final — Opción B: automatización de la revisión de cargas masivas a Shopify

**Problema.** Los catálogos de proveedor (PDF o Excel) se capturan a mano en la plantilla de Shopify (hoja *Productos Mirna*) y se revisan a ojo. Eso produce duplicados, campos vacíos, errores de precio y formatos inconsistentes.

**Solución.** Un núcleo en Python (`core/`) que **lee** los archivos con pandas, **valida** con 5 familias de reglas, **estandariza** solo lo que es seguro (con bitácora antes/después), **calcula precios** con parámetros editables, **convierte** catálogos de proveedor al formato de la plantilla y **reporta** con gráficas y archivos descargables. La app de Streamlit (`app.py`) y esta notebook usan exactamente los mismos módulos.

| Etapa | Módulo |
|---|---|
| Obtención tabular | `core/loader.py` (+ `core/pdf_extract.py` para el PDF de FYNE) |
| Limpieza / transformación | `core/standardizer.py`, `core/pricing.py`, `core/supplier.py` |
| Automatización (reglas) | `core/validators.py`, `core/pipeline.py` |
| Presentación gráfica | `core/charts.py`, `core/report.py` |

> **Supuestos editables** (marcados como tales en todo el proyecto): tipo de cambio, factor de margen, IVA y segundos de revisión manual por fila.
""")

md("## 0. Preparación del entorno\nEn Google Colab, la primera celda instala las dependencias y clona **tu** repositorio del proyecto (el mismo que despliega Streamlit Cloud). Si todavía no está en GitHub, sube el zip del proyecto a Colab y descomprímelo antes. En local no hace nada.")
code(r"""
import os, sys
IN_COLAB = "google.colab" in sys.modules
REPO_PROYECTO = "https://github.com/TU_USUARIO/TU_REPO_DEL_PROYECTO.git"   # <- cambia por tu repositorio
if IN_COLAB:
    !pip -q install streamlit openpyxl pdfplumber
    !git clone -q {REPO_PROYECTO} proyecto
    os.chdir("proyecto")
elif os.path.basename(os.getcwd()) == "notebooks":
    os.chdir("..")
sys.path.insert(0, os.getcwd())
print("Directorio de trabajo:", os.getcwd(), "| Colab:", IN_COLAB)
""")

md(r"""
## 1. Obtención tabular (pandas)

La base se lee **desde el enlace de GitHub** del proyecto. Si no hay internet se usa la copia local en `data/`. Decisiones de lectura y su impacto:

* `sheet_name=None` lee todas las hojas de una vez. Así se elige automáticamente la que más se parece a la plantilla y se cargan las hojas de referencia (*Tipos*, *Categorias*, *Unidades de medida*).
* `dtype=object` evita que pandas "arregle" los datos al leerlos: un precio capturado como texto sigue siendo texto y por eso se puede detectar.
* Se agrega `_fila`, el número de fila **original de Excel**, para que cada incidencia se pueda localizar en el archivo que el equipo abre.
""")
code(r"""
import pandas as pd
from core import config as C
from core.loader import load, read_any

URL = "https://github.com/Joseeduardoacgarcia/BASE-DATOS-PROYECTO/blob/main/Productos%20Rocketer%C3%ADas.xlsx"
LOCAL = "data/Productos Rocketerías.xlsx"
try:
    hojas = read_any(URL)            # convierte el enlace /blob/ a raw y lee con pd.read_excel
    FUENTE = URL
except Exception as e:
    print("Sin acceso a GitHub (", type(e).__name__, ") -> se usa la copia local")
    hojas = read_any(LOCAL); FUENTE = LOCAL
{k: v.shape for k, v in hojas.items()}
""")
code(r"""
tpl = load(LOCAL if FUENTE == LOCAL else URL, "Productos Rocketerías.xlsx")
print("Tipo detectado:", tpl.kind, "| hoja:", tpl.sheet, "| coincidencia con plantilla:", f"{tpl.score_template:.0%}")
print("Avisos:", tpl.warnings or "ninguno")
print("Referencias:", {k: len(v) for k, v in tpl.references.items()})
print("Unidades autorizadas:", tpl.references["unidades"])
tpl.data.iloc[:5, :12]
""")
md(r"""
**Hallazgo de lectura:** la hoja *Unidades de medida* **no tiene encabezado**. Su primera celda, "PIEZA", es una unidad válida. Con una lectura ingenua, PIEZA se tomaría como nombre de columna y se marcaría como unidad no autorizada en 1,185 filas. Por eso esa hoja se lee incluyendo el encabezado como dato.
""")

md("### 1.1 Catálogo del proveedor FYNE (PDF → tabla)\nEl PDF tiene encabezados encimados (`UnidadComFparbaricante`) y celdas pegadas (`(Sold in Pairs)PZA`). Si se extrae como texto línea por línea, se pierden columnas. El extractor asigna cada **carácter** a su columna según su coordenada x y guarda el resultado como Excel. Desde ahí, todo el flujo es tabular con pandas.")
code(r"""
from core.pdf_extract import pdf_to_dataframe, HAS_PDF
if HAS_PDF:
    fyne_pdf = pdf_to_dataframe(open("data/FYNE_NOVIEMBRE_2026.pdf", "rb").read())
    fyne_pdf.to_excel("data/FYNE_NOVIEMBRE_2026.xlsx", index=False)
fyne = load("data/FYNE_NOVIEMBRE_2026.xlsx", ref_src=LOCAL)
print("Tipo detectado:", fyne.kind, "| filas:", len(fyne.data))
print("UnidadCompra:", fyne.data["UnidadCompra"].value_counts().to_dict(),
      "| GrupoArticulos:", fyne.data["GrupoArticulos"].value_counts().to_dict(),
      "| Moneda:", fyne.data["Moneda"].value_counts().to_dict())
fyne.data.head()
""")
md("### 1.2 CSV con otra codificación y separador\nLos reportes exportados llegan a veces en Windows-1252 y con `;` como separador. El cargador prueba varias codificaciones y detecta el separador.")
code(r"""
import tempfile, pathlib
tmp = pathlib.Path(tempfile.mkdtemp()) / "export_windows.csv"
hojas[C.TEMPLATE_SHEET].head(50).to_csv(tmp, sep=";", index=False, encoding="cp1252", errors="replace")
r = load(str(tmp))
print("CSV cp1252 con ';' ->", r.kind, r.data.shape, "| columna con acento intacta:", "Ficha técnica" in r.data.columns)
""")

md("## 2. Exploración: anomalías encontradas en los datos reales")
code(r"""
from core.utils import is_blank
d = tpl.data
vc = lambda c: d[c].value_counts(dropna=False).to_dict()
print("Filas:", len(d), "| Handles únicos:", d["Handle"].dropna().nunique(), "| SKUs:", d["Variant SKU"].dropna().nunique())
print("Status:", vc("Status"))
print("Published Scope:", vc("Published Scope"))
print("Option1 Name:", vc("Option1 Name"))
print("Option2 Name:", vc("Option2 Name"))
print("Filas sin Handle:", int(d["Handle"].map(is_blank).sum()), "-> Vendor:", d.loc[d["Handle"].map(is_blank), "Vendor"].value_counts().to_dict())
print("Filas idénticas (copias):", int(d.drop(columns=C.ROW_COL).duplicated().sum()))
""")
md(r"""
Puntos relevantes:

* **Un Handle repetido no es un duplicado.** Cada producto ocupa varias filas (una por variante y una por imagen): hay 530 productos en 1,517 filas.
* Las **140 filas sin Handle son todas de CLARUS**. Son filas de imagen que quedaron huérfanas. 115 de ellas son copias exactas, y esas copias son todas las filas idénticas del archivo.
* **El brief decía 6 variantes con precio = costo; el código encuentra 5** (todas de MKSOUND). Además hay 2 variantes con precio pero sin costo, otras 2 de MKSOUND con precio apenas por encima del costo (factor 1.02 y 1.16) y una con SKU pero sin precio ni costo.
""")

md(r"""
## 3. Limpieza y transformación (estandarización segura)

Regla de oro: **solo se transforma el formato** y cada cambio queda en una bitácora con su valor antes y después. Los duplicados, los campos vacíos y los errores de precio **no se corrigen solos**, porque corregirlos exige una decisión de negocio; solo se reportan.

| Paso | Qué hace | Por qué es seguro / impacto |
|---|---|---|
| Espacios | quita espacios al inicio/fin, dobles y el espacio duro `\xa0` | `"NEGRO "` y `"NEGRO"` dejan de ser dos valores de opción distintos |
| MAYÚSCULAS | Status, Scope, Command, Vendor, Unidad, Tipo, Subtipos | Shopify y la hoja *Tipos* comparan texto exacto: `Draft` ≠ `DRAFT` |
| Nombres de opción | unifica a la forma **más frecuente del propio archivo** | `Color`/`COLOR` y `Medidas`/`MEDIDA`/`MEDIDAS` partían el filtro de la tienda |
| Números | precio, costo y peso a 2 decimales | la moneda solo admite centavos; evita precios como 6,714.328843 |
| Typos | diccionario editable (Premiun, isoFlare/Isoflare, (Pair)) | solo corrige casos conocidos y verificados; nunca "adivina" |
| Guiones | `–` y `—` → `-` en el título | el mismo modelo aparecía con dos guiones distintos |
| Handle *(apagado)* | slug en minúsculas | **peligroso**: cambiar el Handle de un producto existente crea un duplicado en Shopify |
""")
code(r"""
from core.standardizer import standardize
std, cambios = standardize(tpl.data)
print("Cambios aplicados:", len(cambios), "| filas antes/después:", len(tpl.data), "/", len(std))
cambios.groupby(["regla", "campo"]).size().rename("cambios").reset_index()
""")
code(r"""
# Ejemplos de la bitácora (antes -> después)
cambios.groupby("regla").head(2)[["fila_excel", "handle", "campo", "regla", "antes", "despues"]]
""")

md(r"""
## 4. Automatización: 5 familias de reglas

Cada incidencia lleva `fila_excel, handle, sku, regla, campo, detalle, severidad, valor_actual, sugerencia`.

* **Crítico:** impide una carga correcta (fila sin Handle, precio ≤ costo, variante repetida, categoría inexistente).
* **Advertencia:** se carga, pero con un error visible (GID de nivel padre, Handle con espacios, título distinto dentro del mismo producto).
* **Info:** algo para revisar (peso vacío, factor distinto de la fórmula global).
""")
code(r"""
from core.pricing import PriceParams
from core.validators import validate, summarize
params = PriceParams()            # SUPUESTOS: TC 19.704, factor 2.00, IVA 16 %, tolerancia ±2 %
antes = validate(tpl.data, tpl.references, params)
despues = validate(std, tpl.references, params)
pd.DataFrame({"antes": summarize(antes, tpl.data), "después": summarize(despues, std)})
""")
code(r"""
despues.pivot_table(index=["familia", "regla"], columns="severidad", values="fila_excel",
                    aggfunc="count", fill_value=0)
""")
md(r"""
**Lectura de negocio de las reglas más frecuentes**

* **GID de nivel superior (405 filas):** no es "otro" GID. Apunta a la categoría **padre** (p. ej. `el-2-2` *Equipo de sonido* en lugar de `el-2-2-10` *Altavoces*). Shopify acepta la carga, pero clasifica el producto en una categoría demasiado general, lo que afecta filtros y SEO. Por eso es Advertencia y la sugerencia trae el GID correcto.
* **Factor distinto al esperado (Info):** la fórmula global solo reproduce a FYNE y McINTOSH. Cada Vendor tiene su propio factor efectivo, constante dentro del Vendor (sección 5). Lo anómalo es apartarse del **factor habitual del propio Vendor** (Advertencia) o tener precio ≤ costo (Crítico).
* **Handle con mayúsculas o símbolos:** se reporta una vez por producto. No se corrige por defecto, porque eso crearía duplicados en Shopify.
""")
code(r"""
# Ejemplos concretos y localizables
despues[despues["severidad"] == "Crítico"].groupby("regla").head(2)
""")
md("### 4.1 Validación de escenarios\nLas pruebas automáticas cubren cada familia con los archivos reales y con escenarios sintéticos (precio como texto, `\"consultar\"`, cero, URL sin protocolo, GID de otra categoría, moneda MXN, CSV cp1252, columnas faltantes…).")
code(r"""
import subprocess
out = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], capture_output=True, text=True)
print(out.stdout[-1500:])
""")

md(r"""
## 5. Cálculo de precio y verificación contra Shopify

Fórmula: **variant price = costo (USD) × tipo de cambio × factor × (1 + IVA)**, redondeada a 2 decimales. Primero se verifica si la fórmula reproduce los precios existentes de la plantilla, sin inventar parámetros.
""")
code(r"""
from core.pricing import factor_by_vendor, preview
print(params.formula())
factor_by_vendor(tpl.data, params)
""")
md(r"""
**Conclusión verificada**

* Para FYNE, precio/costo = **45.71328** en las 88 variantes, así que TC × factor × 1.16 = 45.71 y **TC × factor = 39.408**. El archivo **no permite separar** el tipo de cambio del factor. Los valores por defecto (19.704 × 2.00) son una descomposición que reproduce 45.71 exactamente, **no un tipo de cambio confirmado**: hay que capturar el TC real y el factor se ajusta.
* McINTOSH usa el mismo 45.71. Los demás Vendors tienen factores propios y constantes: CLARUS 53.65, VELODYNE 52.05, KLH/MKSOUND 48.55, VISUAL PRODUCTIONS 46.34–47.18, INTER M 42.57.
* **WiiM = 39.408 = 45.71 / 1.16 exactamente**: parece capturado **sin IVA**. Es un hallazgo para confirmar con el área comercial.
""")
code(r"""
preview(tpl.data[tpl.data["Vendor"] == "FYNE AUDIO"], params)
""")

md("## 6. Conversión del catálogo FYNE y conciliación con la plantilla")
code(r"""
from core.pipeline import run_supplier
res_fyne = run_supplier(fyne, params, template=tpl.data)
print("Mapeo sugerido:", res_fyne.extra["mapeo"])
print("Handles reutilizados de la plantilla:", res_fyne.extra["notas"])
rc = res_fyne.extra["conciliacion"]
print(f"SKUs en plantilla: {rc.existe_en_plantilla.sum()}/{len(rc)} | costo coincide: {rc.costo_coincide.sum()} | "
      f"dif. máx. precio calculado vs Shopify: {rc['dif_precio_%'].abs().max():.4f} % | título igual: {rc.titulo_igual.sum()}")
pd.crosstab(rc["unidad_catalogo"], rc["unidad_plantilla"])
""")
md(r"""
* **La fórmula queda confirmada con una segunda fuente:** costo del PDF × 45.71328 = precio de Shopify en los 88 SKUs (diferencia 0.00 %).
* **Unidades:** el PDF dice `PZA` para todo, pero la regla "título con *Pair/Sold in Pairs* → PAR" reproduce la unidad de la plantilla en 62 de 62 casos. Los 5 *Cubitt* traen `KIT` en la columna de unidad. En la plantilla, esa palabra **se pegó al título** al capturar ("…MIDNIGHT BLACK **KIT**"): es un error de captura que la conversión evita.
* **Títulos:** 23 SKUs difieren del PDF. 13 son porque el PDF antepone la serie ("F500S - F5S…"); los otros 10 aparecen después de estandarizar, porque la conversión corrige en el catálogo typos y guiones que la plantilla todavía conserva.
* **Handle:** si el SKU ya existe se reutiliza su Handle. Como el MERGE usa el Handle como llave, generar un slug nuevo crearía 88 productos duplicados.
""")
code(r"""
print("Incidencias específicas del catálogo:")
print(res_fyne.issues_after[res_fyne.issues_after["regla"].isin(["Grupo de artículos atípico", "Moneda distinta de USD"])][["fila_excel", "sku", "regla", "valor_actual", "sugerencia"]].to_string(index=False))
print("\nPendientes por capturar:")
res_fyne.extra["pendientes"]
""")
md("Completar los campos vacíos desde la plantilla (cruce por SKU) baja las incidencias críticas del catálogo de forma drástica:")
code(r"""
sin = run_supplier(fyne, params, template=tpl.data, enrich=False)
pd.DataFrame({"sin conciliación": sin.summary_after, "con conciliación": res_fyne.summary_after}).loc[["criticas", "advertencias", "info", "pct_filas_sin_criticas"]]
""")

md("## 7. Presentación gráfica (sobre los datos ya procesados)")
code(r"""
from core import charts
charts.issues_by_rule(despues)
""")
md("Las tres reglas más grandes (GID de nivel padre, factor por Vendor y Handle) son **sistemáticas**: se corrigen con una sola decisión, no fila por fila. Las críticas se concentran en las filas huérfanas de CLARUS.")
code(r"""
charts.before_after(antes, despues)
""")
md("La estandarización elimina el 39 % de las incidencias de *Precios* (redondeo a 2 decimales) y el 37 % de las de *Formato* (Status, Scope, nombres de opción, espacios). Duplicados, vacíos y jerarquía no cambian, **a propósito**: requieren decisión humana.")
code(r"""
charts.factor_histogram(std, params.multiplier, params.tol_pct)
""")
md("Cada barra gris es un Vendor con su propio factor, y la banda azul es la política global capturada. Las 7 variantes con factor < 10 (precio ≈ costo) son el riesgo financiero más alto: se venderían sin margen.")
code(r"""
charts.pct_rows_by_vendor(std, despues)
""")
code(r"""
charts.issues_by_field(despues)
""")

md(r"""
## 8. Ahorro de tiempo y de errores

* **Tiempo manual (SUPUESTO editable):** 30 s de revisión por fila.
* **Tiempo automático:** medido en esta ejecución.
""")
code(r"""
import time
from core.pipeline import run_template
from core.report import time_savings
res = run_template(tpl, params)
sav = time_savings(len(tpl.data), 30, res.seconds)
print(f"Revisión manual estimada: {sav['manual_horas']} h | automática: {sav['auto_segundos']} s | ahorro: {sav['ahorro_horas']} h por archivo")
print(f"Incidencias detectadas: {len(res.issues_before):,} (críticas {res.summary_before['criticas']}) en {res.summary_before['filas_con_incidencias']:,} filas")
print(f"Corregidas automáticamente y con bitácora: {len(res.changes):,} cambios")
print(f"Filas sin incidencias: {res.summary_before['pct_filas_sin_problemas']} % -> {res.summary_after['pct_filas_sin_problemas']} %")
""")

md("## 9. Exportación: Excel listo para importar + reportes")
code(r"""
from core.report import build_excel, export_frame, summary_table, to_csv_bytes
summ = summary_table(res.summary_before, res.summary_after, sav, params, len(res.changes), "Productos Rocketerías.xlsx", "plantilla")
os.makedirs("salidas", exist_ok=True)
open("salidas/Productos_procesado.xlsx", "wb").write(build_excel(res.processed, summ, res.issues_after, res.changes))
open("salidas/Productos_procesado.csv", "wb").write(to_csv_bytes(export_frame(res.processed)))
open("salidas/Incidencias.csv", "wb").write(to_csv_bytes(res.issues_after))
x = pd.read_excel("salidas/Productos_procesado.xlsx", sheet_name=None)
print({k: v.shape for k, v in x.items()})
print("Mismo orden de columnas que la plantilla:", list(x["Productos Mirna"].columns) == C.TEMPLATE_COLUMNS)
""")

md(r"""
## 10. Publicar la app: Colab → GitHub → Streamlit Community Cloud

Streamlit Cloud ejecuta `app.py` **desde el repositorio de GitHub**. Por eso al repo se sube **la carpeta completa del proyecto**, no solo `app.py`: la app importa los módulos de `core/` e instala lo que dice `requirements.txt`.

| En la raíz del repo | ¿Obligatorio para Streamlit Cloud? |
|---|---|
| `app.py` | Sí: es el *Main file path* |
| `core/` (con `__init__.py`) | Sí: aquí vive toda la lógica |
| `requirements.txt` | Sí: Streamlit Cloud instala estas librerías |
| `data/` | Recomendado: si falta, la app lee la base desde el enlace de GitHub |
| `tests/`, `notebooks/`, `docs/`, `tools/` | No: forman parte del entregable, pero la app no los usa |

**Pasos**
1. Sube el proyecto a tu repo de GitHub, ya sea con la celda de abajo o arrastrando la carpeta en *Add file → Upload files* en github.com.
2. Entra a **share.streamlit.io → Create app → Deploy a public app from GitHub**.
3. Elige *Repository* = tu repo, *Branch* = `main`, *Main file path* = `app.py`. En *Advanced settings* elige Python 3.11 o 3.12.
4. Haz clic en **Deploy**. Cada vez que hagas *push* al repo, la app se actualiza sola.
""")
code(r"""
# OPCIONAL (solo en Colab): sube los cambios del proyecto a tu repo de GitHub.
# Requiere un token personal (GitHub → Settings → Developer settings → Personal access tokens, permiso "repo").
SUBIR_A_GITHUB = False
if IN_COLAB and SUBIR_A_GITHUB:
    from getpass import getpass
    usuario = input("Usuario de GitHub: ")
    token = getpass("Token (no se muestra): ")
    repo = REPO_PROYECTO.replace("https://", f"https://{usuario}:{token}@")
    !git config user.name "{usuario}" && git config user.email "{usuario}@users.noreply.github.com"
    !git add -A && git commit -m "Actualiza app y módulos" && git push {repo} HEAD:main
else:
    print("Para publicar: sube la carpeta del proyecto a GitHub y despliega app.py en share.streamlit.io")
""")
code(r"""
# OPCIONAL: probar la app dentro de Colab antes de subirla (túnel público temporal)
if IN_COLAB:
    !streamlit run app.py --server.port 8501 &>/content/streamlit.log &
    !npx --yes localtunnel --port 8501 & sleep 3; curl -s https://loca.lt/mytunnelpassword; echo " <- contraseña del túnel"
""")

md(r"""
## 11. Conclusiones

1. La revisión deja de depender de la vista: **2,284 incidencias** localizadas por fila en menos de 2 segundos, contra ~12.6 h estimadas de revisión manual.
2. **477 correcciones de formato** se aplican con bitácora. Lo que exige decisión (duplicados, vacíos, precios) se entrega como lista de trabajo con sugerencias.
3. La fórmula de precio queda **verificada con dos fuentes** (plantilla y PDF) para FYNE. Para los demás Vendors se documenta su factor efectivo en vez de inventar parámetros.
4. **Riesgos a atender primero:** 7 variantes de MKSOUND con precio ≈ costo, WiiM aparentemente sin IVA, 140 filas huérfanas de CLARUS y 405 GIDs de nivel padre.
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
      "language_info": {"name": "python"}, "colab": {"provenance": []}}, "nbformat": 4, "nbformat_minor": 5}
json.dump(nb, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("fuente escrita:", sys.argv[1], len(cells), "celdas")
