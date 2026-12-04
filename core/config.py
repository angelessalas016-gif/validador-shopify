"""Configuración central: columnas de la plantilla, catálogos permitidos y supuestos editables.

Todo lo que es SUPUESTO (tipo de cambio, factor, IVA, segundos de revisión) está marcado
como tal y la interfaz permite editarlo.
"""
from __future__ import annotations

# --- Plantilla Shopify (hoja "Productos Mirna"), orden exacto de columnas -----------------
TEMPLATE_SHEET = "Productos Mirna"
TEMPLATE_COLUMNS = [
    "Handle", "Command", "Title", "Unidad de medida", "Body HTML", "Vendor", "Tipo",
    "Subtipo 1", "Subtipo 2", "Categoria", "Subcategoria 1", "Subcategoria 2",
    "Ficha técnica", "Tags Command", "Status", "Published Scope", "Total Inventory Qty",
    "Image Type", "Image Src", "Image Command", "Image Position", "Image Width",
    "Image Height", "Variant Inventory Item ID", "Variant ID", "Variant Command",
    "Option1 Name", "Option1 Value", "Option2 Name", "Option2 Value", "Variant Position",
    "Variant SKU", "variant price", "Peso (Kg)", "Variant Inventory Qty", "variant cost",
    "Gid shopify",
]
REF_SHEETS = {"tipos": "Tipos", "categorias": "Categorias", "unidades": "Unidades de medida"}

# Columna auxiliar con el número de fila original de Excel (encabezado = fila 1)
ROW_COL = "_fila"

# --- Campos clave ---------------------------------------------------------------------------
PRICE, COST, WEIGHT, SKU = "variant price", "variant cost", "Peso (Kg)", "Variant SKU"
OPTION_NAME_COLS = ["Option1 Name", "Option2 Name"]
OPTION_VALUE_COLS = ["Option1 Value", "Option2 Value"]

REQUIRED_ALL_ROWS = ["Handle", "Command"]
REQUIRED_PRODUCT_FIRST_ROW = ["Title", "Unidad de medida", "Vendor", "Tipo", "Subtipo 1",
                              "Categoria", "Status", "Published Scope"]
REQUIRED_VARIANT = [SKU, PRICE, COST]
# (campo, severidad) para vacíos "blandos"
SOFT_PRODUCT_FIELDS = [("Body HTML", "Advertencia"), ("Image Src", "Advertencia")]
SOFT_VARIANT_FIELDS = [(WEIGHT, "Info")]

# --- Valores permitidos ---------------------------------------------------------------------
STATUS_ALLOWED = {"ACTIVE", "DRAFT", "ARCHIVED"}
SCOPE_ALLOWED = {"GLOBAL", "WEB"}
SCOPE_STANDARD = "GLOBAL"          # estándar observado en el archivo (1,501 de 1,517 filas)
COMMAND_ALLOWED = {"MERGE", "NEW", "UPDATE", "REPLACE", "DELETE"}
COMMAND_STANDARD = "MERGE"         # el Handle es la llave del MERGE
FALLBACK_UNITS = ["PIEZA", "PAR", "METROS", "GALON", "SISTEMA", "KIT", "BOLSA", "PAQUETE",
                  "SERVICIO", "BOBINA", "ROLLO", "YARDA", "KILOGRAMOS", "GRAMOS", "CAJA",
                  "LITROS", "PIES"]   # copia de la hoja "Unidades de medida" (respaldo)

SEVERITIES = ["Crítico", "Advertencia", "Info"]
FAMILIES = ["Duplicados", "Campos vacíos", "Precios", "Formato", "Catálogo/jerarquía"]

# --- Estandarización ------------------------------------------------------------------------
UPPER_COLS = ["Status", "Published Scope", "Command", "Vendor", "Unidad de medida", "Tipo",
              "Subtipo 1", "Subtipo 2"]
# Diccionario editable de typos conocidos (literal, sensible a mayúsculas) aplicado al Title
DEFAULT_TYPOS = {
    "Premiun": "Premium",
    "isoFlare": "IsoFlare",
    "Isoflare": "IsoFlare",
    "(Pair)": "(Sold in Pairs)",
}
DASHES = {"–": "-", "—": "-", "−": "-"}   # – — − → -

STANDARDIZE_DEFAULTS = {
    "trim": True, "upper": True, "options": True, "numbers": True,
    "typos": True, "dashes": True, "handle": False,
}

# --- SUPUESTOS de precio (editables en la app) ---------------------------------------------
# El Excel solo permite identificar TC x factor x (1+IVA) = 45.71328 para FYNE AUDIO,
# es decir TC x factor = 39.408. La separación 19.704 x 2.00 es una descomposición que
# reproduce ese valor exactamente; NO es un tipo de cambio confirmado.
DEFAULT_TC = 19.704
DEFAULT_FACTOR = 2.00
DEFAULT_IVA_PCT = 16.0
DEFAULT_TOLERANCE_PCT = 2.0
DEFAULT_SECONDS_PER_ROW = 30   # SUPUESTO: segundos de revisión manual por fila

# --- Conversión de catálogo de proveedor ----------------------------------------------------
SUPPLIER_SYNONYMS = {
    SKU: ["sku", "codigo", "código", "clave", "item", "no. parte", "numero de parte", "part number", "modelo"],
    "Title": ["articulo", "artículo", "descripcion", "descripción", "producto", "nombre", "description", "title"],
    "Unidad de medida": ["unidadcompra", "unidad compra", "unidad", "um", "uom", "unit"],
    "Vendor": ["fabricante", "marca", "brand", "vendor", "proveedor"],
    "_grupo": ["grupoarticulos", "grupo articulos", "grupo", "familia", "categoria", "category"],
    "_moneda": ["moneda", "currency", "divisa"],
    COST: ["costo", "cost", "precio distribuidor", "dealer", "precio compra"],
    "_publico": ["publico", "público", "precio publico", "msrp", "retail", "pvp"],
}
UNIT_MAP = {"PZA": "PIEZA", "PZ": "PIEZA", "PZAS": "PIEZA", "PIEZAS": "PIEZA", "PC": "PIEZA",
            "PCS": "PIEZA", "EA": "PIEZA", "PAIR": "PAR", "PR": "PAR", "PARES": "PAR",
            "MTS": "METROS", "M": "METROS", "FT": "PIES"}
PAIR_PATTERNS = [r"\(pair\)", r"sold in pairs", r"\bpair\b"]
GENERIC_GROUPS = {"ARTICULOS", "ARTÍCULOS", "VARIOS", "GENERAL", "OTROS"}

TEMPLATE_MATCH_THRESHOLD = 0.6
GITHUB_DATA_URL = ("https://raw.githubusercontent.com/Joseeduardoacgarcia/BASE-DATOS-PROYECTO/"
                   "main/Productos%20Rocketer%C3%ADas.xlsx")
