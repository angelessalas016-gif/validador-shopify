"""
VALIDADOR DE CATÁLOGO PARA SHOPIFY
==================================
Herramienta para revisar la plantilla de carga masiva de productos ("Productos Mirna")
antes de subirla a Shopify, y para convertir catálogos de proveedor (como FYNE).

Qué hace, en 4 pasos:
  1. LEE los archivos con pandas (igual que pd.read_csv(url) o pd.read_excel(url)).
  2. REVISA cada fila con 5 grupos de reglas: duplicados, campos vacíos, precios,
     formato y catálogo.
  3. CORRIGE solo lo seguro (mayúsculas, espacios, decimales, typos) y anota cada cambio.
  4. MUESTRA gráficas y permite descargar el archivo corregido y el reporte.

Para correrla:  streamlit run app.py
"""

import io
import re
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st


# =============================================================================
# 1. CONFIGURACIÓN
# =============================================================================

# Enlaces a los datos en GitHub (enlace "raw" = el archivo directo, como el del profe)
URL_PLANTILLA = ("https://raw.githubusercontent.com/Joseeduardoacgarcia/BASE-DATOS-PROYECTO/"
                 "main/Productos%20Rocketer%C3%ADas.xlsx")
URL_FYNE = ("https://raw.githubusercontent.com/angelessalas016-gif/validador-shopify/"
            "main/data/FYNE_NOVIEMBRE_2026.xlsx")

HOJA_PRODUCTOS = "Productos Mirna"

# Valores por defecto de la fórmula de precio. SON SUPUESTOS: se pueden cambiar en la app.
# El Excel solo deja saber que  TC x factor x 1.16 = 45.71  para FYNE.
TC_DEFAULT = 19.704      # tipo de cambio USD -> MXN (supuesto)
FACTOR_DEFAULT = 2.00    # margen (supuesto)
IVA_DEFAULT = 16.0       # %
TOLERANCIA_DEFAULT = 2.0 # % de diferencia permitida en el factor
SEGUNDOS_POR_FILA = 30   # supuesto: tiempo de revisión manual por fila

STATUS_VALIDOS = {"ACTIVE", "DRAFT", "ARCHIVED"}
SCOPE_VALIDOS = {"GLOBAL", "WEB"}

# Typos conocidos que se corrigen en el título (se puede editar en la app)
TYPOS = {"Premiun": "Premium", "isoFlare": "IsoFlare", "Isoflare": "IsoFlare",
         "(Pair)": "(Sold in Pairs)"}

COLUMNAS_MAYUSCULAS = ["Status", "Published Scope", "Command", "Vendor", "Unidad de medida",
                       "Tipo", "Subtipo 1", "Subtipo 2"]

COLORES = {"Crítico": "#D64545", "Advertencia": "#F0A830", "Info": "#9AA5B1"}
AZUL, AZUL_CLARO, GRIS = "#1F4E79", "#BBD3EA", "#C9CED6"


# =============================================================================
# 2. FUNCIONES DE APOYO
# =============================================================================

def vacio(valor):
    """True si la celda está vacía o solo tiene espacios."""
    if valor is None:
        return True
    if isinstance(valor, float) and np.isnan(valor):
        return True
    return isinstance(valor, str) and valor.strip() == ""


def a_numero(valor):
    """Convierte a número. Devuelve None si no se puede (ej. 'consultar')."""
    if vacio(valor):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).replace("$", "").replace(",", "").strip()
    try:
        return float(texto)
    except ValueError:
        return None


def columna_numero(serie):
    """Convierte una columna completa a números (lo que no es número queda vacío)."""
    return pd.to_numeric(serie.map(a_numero), errors="coerce")


def mas_de_2_decimales(numero):
    return abs(numero * 100 - round(numero * 100)) > 1e-6


def texto_limpio(valor):
    """Texto en mayúsculas y sin espacios extra, para comparar."""
    return "" if vacio(valor) else " ".join(str(valor).split()).upper()


def a_handle(texto):
    """Convierte un texto en Handle válido: 'M40T Black' -> 'm40t-black'."""
    texto = str(texto).lower()
    for a, b in zip("áéíóúñü", "aeiounu"):
        texto = texto.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", texto).strip("-")


# =============================================================================
# 3. LECTURA DE DATOS (pandas)
# =============================================================================

@st.cache_data(show_spinner="Leyendo el archivo...")
def leer_excel(origen):
    """Lee TODAS las hojas del Excel. Devuelve un diccionario {nombre_hoja: tabla}."""
    return pd.read_excel(origen, sheet_name=None)


def preparar_productos(df):
    """Agrega la columna _fila = número de fila en Excel (la fila 1 es el encabezado)."""
    df = df.copy()
    df.insert(0, "_fila", df.index + 2)
    return df


def leer_referencias(hojas):
    """Hojas de apoyo de la plantilla: tipos válidos, categorías con su GID y unidades."""
    tipos = hojas["Tipos"].fillna("")
    tipos_validos = {(texto_limpio(a), texto_limpio(b), texto_limpio(c))
                     for a, b, c in tipos.iloc[:, :3].values}

    cat = hojas["Categorias"].fillna("")
    gid_por_categoria = {(texto_limpio(a), texto_limpio(b), texto_limpio(c)): str(g).strip()
                         for a, b, c, g in cat.iloc[:, :4].values}

    # La hoja de unidades NO tiene encabezado: su primera celda ("PIEZA") también es una unidad
    hoja_u = hojas["Unidades de medida"]
    unidades = {texto_limpio(hoja_u.columns[0])} | {texto_limpio(u) for u in hoja_u.iloc[:, 0] if not vacio(u)}
    return {"tipos": tipos_validos, "categorias": gid_por_categoria, "unidades": unidades}


# =============================================================================
# 4. REGLAS DE VALIDACIÓN (solo reportan, no cambian nada)
# =============================================================================

def es_variante(fila):
    """Una fila es variante si trae SKU, precio, costo o valor de opción."""
    return any(not vacio(fila.get(c)) for c in ["Variant SKU", "variant price", "variant cost", "Option1 Value"])


def nombre_opcion_frecuente(df):
    """Para cada nombre de opción (COLOR/Color, MEDIDAS/Medidas/MEDIDA) elige la forma más usada."""
    conteo = pd.concat([df["Option1 Name"], df["Option2 Name"]]).dropna().astype(str).str.strip().value_counts()
    elegido = {}
    for nombre, veces in conteo.items():
        clave = nombre.upper().rstrip("S")       # MEDIDAS y MEDIDA cuentan como la misma
        if clave not in elegido:                 # value_counts ya viene de mayor a menor
            elegido[clave] = nombre
    return elegido


def validar(df, ref, multiplicador, tolerancia):
    """Revisa la tabla y devuelve una tabla de incidencias (una fila por problema)."""
    incidencias = []

    def anotar(fila, grupo, regla, campo, severidad, detalle, sugerencia=""):
        valor = fila.get(campo, "") if campo in fila else ""
        incidencias.append({
            "fila_excel": int(fila["_fila"]), "handle": "" if vacio(fila.get("Handle")) else fila["Handle"],
            "sku": "" if vacio(fila.get("Variant SKU")) else str(fila["Variant SKU"]),
            "grupo": grupo, "regla": regla, "campo": campo, "severidad": severidad,
            "detalle": detalle, "valor_actual": "" if vacio(valor) else str(valor), "sugerencia": sugerencia,
        })

    columnas_datos = [c for c in df.columns if c != "_fila"]
    vistos_fila, vistos_sku, vistos_variante, vistos_imagen, vistos_handle = {}, {}, {}, {}, set()
    opcion_correcta = nombre_opcion_frecuente(df)

    # Factor habitual (precio/costo) de cada marca = la mediana de sus variantes
    precios = columna_numero(df["variant price"])
    costos = columna_numero(df["variant cost"])
    factor = precios / costos
    factor_marca = factor[costos > 0].groupby(df["Vendor"].map(texto_limpio)).median()

    for i, fila in df.iterrows():
        handle = texto_limpio(fila["Handle"])
        variante = es_variante(fila)

        # ---------- GRUPO 1: DUPLICADOS ----------
        firma = tuple("" if vacio(fila[c]) else str(fila[c]).strip() for c in columnas_datos)
        if firma in vistos_fila:
            anotar(fila, "Duplicados", "Fila repetida", "(fila completa)", "Crítico",
                   f"Es copia exacta de la fila {vistos_fila[firma]}", "Eliminar la copia")
            continue                                   # una copia no se revisa dos veces
        vistos_fila[firma] = fila["_fila"]

        sku = texto_limpio(fila["Variant SKU"])
        if sku:
            if sku in vistos_sku:
                anotar(fila, "Duplicados", "SKU repetido", "Variant SKU", "Crítico",
                       f"El SKU ya está en la fila {vistos_sku[sku]}", "Usar un SKU único")
            vistos_sku.setdefault(sku, fila["_fila"])

        opciones = (texto_limpio(fila["Option1 Value"]), texto_limpio(fila["Option2 Value"]))
        if handle and any(opciones):
            clave = (handle, opciones)
            if clave in vistos_variante:
                anotar(fila, "Duplicados", "Variante repetida", "Option1 Value", "Crítico",
                       f"Mismas opciones que la fila {vistos_variante[clave]}: Shopify no acepta dos variantes iguales",
                       "Diferenciar el valor de la opción")
            vistos_variante.setdefault(clave, fila["_fila"])

        if handle and not vacio(fila["Image Src"]):
            clave = (handle, str(fila["Image Src"]).strip())
            if clave in vistos_imagen:
                anotar(fila, "Duplicados", "Imagen repetida", "Image Src", "Advertencia",
                       f"La misma imagen ya está en la fila {vistos_imagen[clave]}", "Quitar la imagen repetida")
            vistos_imagen.setdefault(clave, fila["_fila"])

        # ---------- GRUPO 2: CAMPOS VACÍOS ----------
        if not handle:
            anotar(fila, "Campos vacíos", "Fila sin Handle", "Handle", "Crítico",
                   "Sin Handle, Shopify no sabe a qué producto pertenece la fila", "Asignar el Handle del producto")
        primera_fila = handle and handle not in vistos_handle
        if primera_fila:
            vistos_handle.add(handle)
            for campo in ["Title", "Vendor", "Unidad de medida", "Tipo", "Subtipo 1", "Categoria", "Status"]:
                if vacio(fila[campo]):
                    anotar(fila, "Campos vacíos", "Dato del producto vacío", campo, "Crítico",
                           "Obligatorio en la primera fila del producto", "Capturar el dato")
        if handle and variante:
            for campo in ["Variant SKU", "variant price", "variant cost"]:
                if vacio(fila[campo]):
                    anotar(fila, "Campos vacíos", "Dato de la variante vacío", campo, "Crítico",
                           "Obligatorio en cada variante", "Capturar el dato")

        # ---------- GRUPO 3: PRECIOS ----------
        precio, costo = a_numero(fila["variant price"]), a_numero(fila["variant cost"])
        if not vacio(fila["variant price"]) and precio is None:
            anotar(fila, "Precios", "Precio no numérico", "variant price", "Crítico",
                   "El precio no es un número", "Capturar solo el número")
        if precio is not None and mas_de_2_decimales(precio):
            anotar(fila, "Precios", "Precio con más de 2 decimales", "variant price", "Advertencia",
                   "Los precios solo llevan centavos", f"{precio:.2f}")
        if precio and costo:
            f = precio / costo
            if precio <= costo:
                anotar(fila, "Precios", "Precio menor o igual al costo", "variant price", "Crítico",
                       f"Precio {precio:,.2f} y costo {costo:,.2f}: se vendería sin ganancia",
                       f"Con la fórmula: {costo * multiplicador:,.2f}")
            else:
                habitual = factor_marca.get(texto_limpio(fila["Vendor"]))
                if habitual and abs(f / habitual - 1) > tolerancia / 100:
                    anotar(fila, "Precios", "Factor distinto al de su marca", "variant price", "Advertencia",
                           f"Precio/costo = {f:.2f}; la marca usa {habitual:.2f}",
                           f"Con el factor de la marca: {costo * habitual:,.2f}")
                if abs(f / multiplicador - 1) > tolerancia / 100:
                    anotar(fila, "Precios", "Factor distinto a la fórmula", "variant price", "Info",
                           f"Precio/costo = {f:.2f}; la fórmula da {multiplicador:.2f}",
                           f"Con la fórmula: {costo * multiplicador:,.2f}")

        # ---------- GRUPO 4: FORMATO ----------
        for campo, validos in [("Status", STATUS_VALIDOS), ("Published Scope", SCOPE_VALIDOS)]:
            v = fila[campo]
            if not vacio(v):
                if texto_limpio(v) not in validos:
                    anotar(fila, "Formato", f"{campo} no válido", campo, "Crítico",
                           f"Valores permitidos: {', '.join(sorted(validos))}", "Corregir el valor")
                elif str(v) != texto_limpio(v):
                    anotar(fila, "Formato", f"{campo} sin mayúsculas", campo, "Advertencia",
                           "El estándar del archivo es MAYÚSCULAS", texto_limpio(v))

        for campo in ["Option1 Name", "Option2 Name"]:
            v = fila[campo]
            if not vacio(v):
                correcto = opcion_correcta.get(str(v).strip().upper().rstrip("S"))
                if correcto and str(v).strip() != correcto:
                    anotar(fila, "Formato", "Nombre de opción inconsistente", campo, "Advertencia",
                           f"En el archivo se usa más '{correcto}'", correcto)

        if not vacio(fila["Unidad de medida"]) and texto_limpio(fila["Unidad de medida"]) not in ref["unidades"]:
            anotar(fila, "Formato", "Unidad no autorizada", "Unidad de medida", "Crítico",
                   "No está en la hoja 'Unidades de medida'", "Elegir una unidad de la lista")

        if primera_fila and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(fila["Handle"])):
            anotar(fila, "Formato", "Handle con mayúsculas, espacios o símbolos", "Handle", "Advertencia",
                   "No se corrige solo: cambiar el Handle de un producto existente crea un duplicado en Shopify",
                   a_handle(fila["Handle"]))

        for campo in columnas_datos:
            v = fila[campo]
            if isinstance(v, str) and v.strip() and v != " ".join(v.split()) and campo != "Body HTML":
                anotar(fila, "Formato", "Espacios de más", campo, "Info",
                       "Espacios al inicio, al final o dobles", " ".join(v.split()))

        # ---------- GRUPO 5: CATÁLOGO ----------
        if not vacio(fila["Tipo"]):
            combinacion = (texto_limpio(fila["Tipo"]), texto_limpio(fila["Subtipo 1"]), texto_limpio(fila["Subtipo 2"]))
            if combinacion not in ref["tipos"]:
                anotar(fila, "Catálogo", "Tipo › Subtipo inexistente", "Tipo", "Crítico",
                       f"'{' › '.join(x for x in combinacion if x)}' no está en la hoja 'Tipos'",
                       "Elegir una combinación válida")
        if not vacio(fila["Categoria"]):
            ruta = (texto_limpio(fila["Categoria"]), texto_limpio(fila["Subcategoria 1"]), texto_limpio(fila["Subcategoria 2"]))
            gid = "" if vacio(fila["Gid shopify"]) else str(fila["Gid shopify"]).strip()
            correcto = ref["categorias"].get(ruta)
            if correcto is None:
                anotar(fila, "Catálogo", "Categoría inexistente", "Categoria", "Crítico",
                       "La ruta no está en la hoja 'Categorias'", "Elegir una categoría válida")
            elif gid and gid != correcto:
                if correcto.startswith(gid + "-"):
                    anotar(fila, "Catálogo", "GID de la categoría padre", "Gid shopify", "Advertencia",
                           "Apunta a una categoría más general que la capturada", correcto)
                else:
                    anotar(fila, "Catálogo", "GID de otra categoría", "Gid shopify", "Crítico",
                           "El GID no corresponde a la categoría", correcto)

    return pd.DataFrame(incidencias, columns=["fila_excel", "handle", "sku", "grupo", "regla", "campo",
                                              "severidad", "detalle", "valor_actual", "sugerencia"])


# =============================================================================
# 5. ESTANDARIZACIÓN (corrige solo lo seguro y anota cada cambio)
# =============================================================================

def estandarizar(df, opciones, typos):
    """Devuelve (tabla_corregida, bitácora_de_cambios). No toca duplicados, vacíos ni precios mal."""
    df = df.copy()
    cambios = []

    def cambiar(i, campo, nuevo, motivo):
        antes = df.at[i, campo]
        if str(antes) != str(nuevo):
            cambios.append({"fila_excel": int(df.at[i, "_fila"]), "handle": df.at[i, "Handle"],
                            "campo": campo, "cambio": motivo, "antes": antes, "despues": nuevo})
            df.at[i, campo] = nuevo

    opcion_correcta = nombre_opcion_frecuente(df)
    for i in df.index:
        for campo in df.columns:
            v = df.at[i, campo]
            if opciones["espacios"] and isinstance(v, str) and campo != "Body HTML" and v != " ".join(v.split()):
                cambiar(i, campo, " ".join(v.split()), "Quitar espacios de más")

        if opciones["mayusculas"]:
            for campo in COLUMNAS_MAYUSCULAS:
                v = df.at[i, campo]
                if isinstance(v, str) and v != v.upper():
                    cambiar(i, campo, v.upper(), "Pasar a MAYÚSCULAS")

        if opciones["opciones"]:
            for campo in ["Option1 Name", "Option2 Name"]:
                v = df.at[i, campo]
                if isinstance(v, str):
                    correcto = opcion_correcta.get(v.strip().upper().rstrip("S"), v)
                    cambiar(i, campo, correcto, "Unificar nombre de opción")

        if opciones["decimales"]:
            for campo in ["variant price", "variant cost", "Peso (Kg)"]:
                n = a_numero(df.at[i, campo])
                if n is not None and (mas_de_2_decimales(n) or isinstance(df.at[i, campo], str)):
                    cambiar(i, campo, round(n, 2), "Dejar en 2 decimales")

        titulo = df.at[i, "Title"]
        if isinstance(titulo, str):
            nuevo = titulo
            if opciones["typos"]:
                for mal, bien in typos.items():
                    nuevo = nuevo.replace(mal, bien)
            if opciones["guiones"]:
                nuevo = nuevo.replace("–", "-").replace("—", "-")
            cambiar(i, "Title", nuevo, "Corregir typo / guion en el título")

    return df, pd.DataFrame(cambios, columns=["fila_excel", "handle", "campo", "cambio", "antes", "despues"])


# =============================================================================
# 6. PRECIOS
# =============================================================================

def factor_por_marca(df, multiplicador, tolerancia):
    """Factor precio/costo de cada marca y si coincide con la fórmula."""
    precio = columna_numero(df["variant price"])
    costo = columna_numero(df["variant cost"])
    tabla = pd.DataFrame({"Marca": df["Vendor"].map(texto_limpio), "factor": precio / costo})
    tabla = tabla[(costo > 0) & precio.notna()]
    resumen = tabla.groupby("Marca")["factor"].agg(Variantes="count", Factor="median").reset_index()
    resumen["Fórmula"] = multiplicador
    resumen["Diferencia %"] = (100 * (resumen["Factor"] / multiplicador - 1)).round(1)
    resumen["¿Coincide?"] = np.where(resumen["Diferencia %"].abs() <= tolerancia, "✅ Sí", "No")
    resumen["Factor"] = resumen["Factor"].round(3)
    return resumen.sort_values("Factor", ascending=False)


# =============================================================================
# 7. CATÁLOGO DE PROVEEDOR -> formato de la plantilla
# =============================================================================

def convertir_catalogo(cat, plantilla, columnas, multiplicador):
    """Convierte el catálogo del proveedor a las columnas de la plantilla y lo compara por SKU."""
    plant = plantilla[plantilla["Variant SKU"].notna()].copy()
    plant["clave"] = plant["Variant SKU"].map(texto_limpio)
    plant = plant.drop_duplicates("clave").set_index("clave")

    filas, comparacion = [], []
    grupos = cat[columnas["grupo"]].map(texto_limpio).value_counts() if columnas.get("grupo") else pd.Series(dtype=int)
    for _, r in cat.iterrows():
        sku, titulo = str(r[columnas["sku"]]).strip(), str(r[columnas["titulo"]]).strip()
        costo = a_numero(r[columnas["costo"]])
        unidad = texto_limpio(r[columnas["unidad"]]) if columnas.get("unidad") else ""
        # Regla de unidades: PZA -> PIEZA; si el título dice "Pair" o "Sold in Pairs" -> PAR
        if re.search(r"pair", titulo, re.I):
            unidad = "PAR"
        elif unidad in ("PZA", "PZ", "PZAS"):
            unidad = "PIEZA"
        existe = plant.loc[texto_limpio(sku)] if texto_limpio(sku) in plant.index else None
        precio = round(costo * multiplicador, 2) if costo else None
        filas.append({
            # Si el SKU ya existe se usa SU Handle: con MERGE, un Handle nuevo crearía un duplicado
            "Handle": existe["Handle"] if existe is not None else a_handle(titulo),
            "Command": "MERGE", "Title": titulo, "Unidad de medida": unidad or None,
            "Vendor": texto_limpio(r[columnas["marca"]]) if columnas.get("marca") else None,
            "Variant SKU": sku, "variant price": precio, "variant cost": costo,
        })
        grupo = texto_limpio(r[columnas["grupo"]]) if columnas.get("grupo") else ""
        comparacion.append({
            "SKU": sku, "Título catálogo": titulo, "¿Existe en Shopify?": "Sí" if existe is not None else "Nuevo",
            "Costo catálogo": costo,
            "Costo Shopify": a_numero(existe["variant cost"]) if existe is not None else None,
            "Precio Shopify": a_numero(existe["variant price"]) if existe is not None else None,
            "Precio calculado": precio,
            "Unidad catálogo": unidad, "Unidad Shopify": existe["Unidad de medida"] if existe is not None else None,
            "Aviso": "Grupo atípico: '" + str(r[columnas["grupo"]]) + "'" if grupo and grupos.get(grupo, 0) == 1 else "",
        })
    comp = pd.DataFrame(comparacion)
    comp["¿Costo igual?"] = np.where((comp["Costo catálogo"] - comp["Costo Shopify"]).abs() < 0.005, "Sí", "No")
    comp["Diferencia precio %"] = (100 * (comp["Precio calculado"] / comp["Precio Shopify"] - 1)).round(2)
    return pd.DataFrame(filas), comp


# =============================================================================
# 8. GRÁFICAS
# =============================================================================

def _estilo(ax, titulo):
    ax.set_title(titulo, loc="left", fontsize=13, fontweight="bold", color="#1B2631", pad=12)
    for lado in ["top", "right"]:
        ax.spines[lado].set_visible(False)
    for lado in ["left", "bottom"]:
        ax.spines[lado].set_color(GRIS)
    ax.tick_params(colors="#55606E", labelsize=9)
    ax.set_axisbelow(True)


def grafica_reglas(inc):
    """Barras: cuántas incidencias hay por regla, de color según la severidad."""
    tabla = inc.pivot_table(index="regla", columns="severidad", values="fila_excel", aggfunc="count", fill_value=0)
    tabla = tabla.reindex(columns=[s for s in COLORES if s in tabla.columns])
    tabla = tabla.loc[tabla.sum(axis=1).sort_values().index].tail(12)
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(tabla) + 1.3))
    izquierda = np.zeros(len(tabla))
    for sev in tabla.columns:
        ax.barh(tabla.index, tabla[sev], left=izquierda, color=COLORES[sev], label=sev, height=0.65,
                edgecolor="white", linewidth=1.5)
        izquierda += tabla[sev].values
    for y, total in enumerate(izquierda):
        ax.text(total + izquierda.max() * 0.01, y, f"{int(total):,}", va="center", fontsize=9, color="#55606E")
    ax.xaxis.grid(True, color="#EEF1F4")
    ax.set_xlim(0, izquierda.max() * 1.12)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    _estilo(ax, "¿Qué problemas hay y qué tan graves son?")
    fig.tight_layout()
    return fig


def grafica_antes_despues(antes, despues):
    grupos = ["Duplicados", "Campos vacíos", "Precios", "Formato", "Catálogo"]
    a = antes["grupo"].value_counts().reindex(grupos, fill_value=0)
    d = despues["grupo"].value_counts().reindex(grupos, fill_value=0)
    x = np.arange(len(grupos))
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.bar(x - 0.2, a, 0.38, color=GRIS, label="Antes")
    ax.bar(x + 0.2, d, 0.38, color=AZUL, label="Después de corregir")
    tope = max(a.max(), 1)
    for i in range(len(grupos)):
        ax.text(i - 0.2, a.iloc[i] + tope * 0.02, f"{a.iloc[i]:,}", ha="center", fontsize=8, color="#55606E")
        ax.text(i + 0.2, d.iloc[i] + tope * 0.02, f"{d.iloc[i]:,}", ha="center", fontsize=8, color="#1B2631")
        if a.iloc[i] and d.iloc[i] != a.iloc[i]:
            ax.text(i, max(a.iloc[i], d.iloc[i]) + tope * 0.12, f"{100 * (d.iloc[i] / a.iloc[i] - 1):+.0f}%",
                    ha="center", fontsize=10, fontweight="bold", color="#1E8449")
    ax.set_xticks(x, grupos)
    ax.set_ylim(0, tope * 1.3)
    ax.yaxis.grid(True, color="#EEF1F4")
    ax.legend(frameon=False, fontsize=9)
    _estilo(ax, "Incidencias antes y después de la corrección automática")
    fig.tight_layout()
    return fig


def grafica_factor(df, multiplicador, tolerancia):
    """Histograma del factor precio/costo con la banda que marca la fórmula."""
    f = (columna_numero(df["variant price"]) / columna_numero(df["variant cost"])).dropna()
    f = f[np.isfinite(f)]
    bajos, normales = f[f < 10], f[f >= 10]
    lo, hi = multiplicador * (1 - tolerancia / 100), multiplicador * (1 + tolerancia / 100)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.axvspan(lo, hi, color=AZUL_CLARO, alpha=0.7, label=f"Rango de la fórmula ({lo:.1f} a {hi:.1f})")
    ax.hist(normales, bins=np.arange(np.floor(normales.min()) - 1, np.ceil(normales.max()) + 1.5, 0.5),
            color=AZUL, edgecolor="white")
    ax.set_ylim(0, ax.get_ylim()[1] * 1.3)
    ax.yaxis.grid(True, color="#EEF1F4")
    ax.set_xlabel("Precio en pesos ÷ costo en dólares", color="#55606E")
    ax.set_ylabel("Variantes", color="#55606E")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    if len(bajos):
        ax.text(0.99, 0.96, f"⚠ {len(bajos)} variantes con precio ≈ costo\n(fuera de la gráfica)",
                transform=ax.transAxes, ha="right", va="top", fontsize=9, color="#922B21",
                bbox=dict(boxstyle="round,pad=0.4", fc="#FDEDEC", ec=COLORES["Crítico"]))
    _estilo(ax, "¿Cuántas veces el costo se cobra cada producto?")
    fig.tight_layout()
    return fig


def grafica_marcas(df, inc):
    """% de filas con problemas (críticos o advertencias) en cada marca."""
    malas = set(inc.loc[inc["severidad"].isin(["Crítico", "Advertencia"]), "fila_excel"])
    tabla = pd.DataFrame({"marca": df["Vendor"].map(texto_limpio).replace("", "(sin marca)"),
                          "mal": df["_fila"].isin(malas)})
    resumen = tabla.groupby("marca")["mal"].mean().mul(100).sort_values()
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(resumen) + 1.3))
    ax.barh(resumen.index, resumen.values, color=AZUL, height=0.6)
    for y, v in enumerate(resumen.values):
        ax.text(v + 1, y, f"{v:.0f}%", va="center", fontsize=9, color="#55606E")
    ax.set_xlim(0, 112)
    ax.xaxis.grid(True, color="#EEF1F4")
    _estilo(ax, "% de filas con problemas por marca")
    fig.tight_layout()
    return fig


# =============================================================================
# 9. DESCARGAS
# =============================================================================

def excel_para_descargar(productos, columnas_originales, otras_hojas=None):
    """Excel cuya primera hoja, 'Productos Mirna', queda lista para importar (mismas columnas y orden).
    otras_hojas = {"Resumen": tabla, "Incidencias": tabla, ...}"""
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as excel:
        productos.reindex(columns=columnas_originales).to_excel(excel, sheet_name=HOJA_PRODUCTOS, index=False)
        for nombre, tabla in (otras_hojas or {}).items():
            tabla.to_excel(excel, sheet_name=nombre, index=False)
        for hoja in excel.book.worksheets:                 # encabezados fijos y ancho de columnas
            hoja.freeze_panes = "A2"
            for columna in hoja.columns:
                ancho = max(len(str(c.value or "")) for c in list(columna)[:200])
                hoja.column_dimensions[columna[0].column_letter].width = min(max(ancho + 2, 10), 50)
    return salida.getvalue()


# =============================================================================
# 10. INTERFAZ (lo que se ve en Streamlit)
# =============================================================================

ESTILO = """
<style>
.block-container {padding-top: 1.5rem; max-width: 1300px;}
.encabezado {background: linear-gradient(120deg, #13294B 0%, #1F4E79 60%, #2E75B6 100%);
             color: white; padding: 26px 32px; border-radius: 14px; margin-bottom: 22px;}
.encabezado h1 {color: white; font-size: 1.9rem; margin: 0 0 4px 0;}
.encabezado p {color: #D6E4F0; margin: 0; font-size: 1rem;}
.tarjeta {background: white; border: 1px solid #E3E8EE; border-radius: 12px; padding: 16px 18px;
          box-shadow: 0 1px 3px rgba(16,24,40,.06); height: 100%;}
.tarjeta .etiqueta {color: #5B6B7B; font-size: .82rem; text-transform: uppercase; letter-spacing: .04em;}
.tarjeta .valor {color: #13294B; font-size: 1.75rem; font-weight: 700; margin-top: 4px;}
.tarjeta .nota {color: #7B8794; font-size: .8rem; margin-top: 2px;}
.tarjeta.rojo {border-left: 5px solid #D64545;} .tarjeta.ambar {border-left: 5px solid #F0A830;}
.tarjeta.verde {border-left: 5px solid #1E8449;} .tarjeta.azul {border-left: 5px solid #1F4E79;}
.explica {background: #F4F8FB; border-radius: 10px; padding: 12px 16px; color: #34495E;
          font-size: .93rem; margin-bottom: 14px; border: 1px solid #E1EAF2;}
</style>
"""


def tarjeta(columna, etiqueta, valor, nota="", color="azul"):
    columna.markdown(f'<div class="tarjeta {color}"><div class="etiqueta">{etiqueta}</div>'
                     f'<div class="valor">{valor}</div><div class="nota">{nota}</div></div>',
                     unsafe_allow_html=True)


def explica(texto):
    st.markdown(f'<div class="explica">{texto}</div>', unsafe_allow_html=True)


def seccion_catalogo(df, columnas_originales, multiplicador):
    """Pestaña del catálogo de proveedor. Usa 'return' (no st.stop) para no cortar las demás pestañas."""
    fuente = st.radio("Catálogo", ["FYNE (GitHub)", "Subir catálogo (.xlsx o .csv)"], horizontal=True)
    try:
        if fuente == "FYNE (GitHub)":
            catalogo = pd.read_excel(URL_FYNE)
        else:
            archivo = st.file_uploader("Catálogo del proveedor", type=["xlsx", "csv"])
            if archivo is None:
                st.info("Sube el catálogo para convertirlo.")
                return
            catalogo = pd.read_csv(archivo) if archivo.name.endswith(".csv") else pd.read_excel(archivo)
    except Exception as error:
        st.error(f"No pude leer el catálogo: {error}")
        return

    # Columnas: se proponen por su nombre y el usuario puede cambiarlas
    nombres = list(catalogo.columns)
    etiquetas = {"sku": ("SKU", ["sku", "codigo", "clave"]),
                 "titulo": ("Título", ["articulo", "artículo", "descripcion"]),
                 "costo": ("Costo", ["costo", "cost"]), "unidad": ("Unidad", ["unidadcompra", "unidad"]),
                 "marca": ("Marca", ["fabricante", "marca"]), "grupo": ("Grupo", ["grupoarticulos", "grupo"])}
    columnas, col = {}, st.columns(6)
    for k, (clave, (etiqueta, sinonimos)) in enumerate(etiquetas.items()):
        sugerida = next((n for n in nombres if str(n).strip().lower() in sinonimos), None)
        lista = ["(ninguna)"] + nombres
        elegida = col[k].selectbox(etiqueta, lista, index=lista.index(sugerida) if sugerida else 0)
        columnas[clave] = None if elegida == "(ninguna)" else elegida
    if not (columnas["sku"] and columnas["titulo"] and columnas["costo"]):
        st.warning("Elige al menos las columnas de SKU, Título y Costo.")
        return

    convertido, comparacion = convertir_catalogo(catalogo, df, columnas, multiplicador)
    existentes = (comparacion["¿Existe en Shopify?"] == "Sí").sum()
    c = st.columns(4)
    tarjeta(c[0], "Productos en el catálogo", f"{len(comparacion):,}", "", "azul")
    tarjeta(c[1], "Ya existen en Shopify", f"{existentes:,}", "se usa su mismo Handle", "verde")
    tarjeta(c[2], "Costo igual al de Shopify", f"{(comparacion['¿Costo igual?'] == 'Sí').sum():,}", "", "verde")
    dif = comparacion["Diferencia precio %"].abs().max()
    tarjeta(c[3], "Diferencia máx. de precio", "—" if pd.isna(dif) else f"{dif:.2f}%",
            "precio calculado vs Shopify", "verde" if not pd.isna(dif) and dif < 1 else "ambar")
    st.write("")
    st.dataframe(comparacion, width="stretch", hide_index=True, height=380)
    avisos = comparacion[comparacion["Aviso"] != ""]
    if len(avisos):
        st.warning("Revisar: " + "; ".join(f"{s} → {a}" for s, a in zip(avisos["SKU"], avisos["Aviso"])))
    st.download_button("⬇️ Catálogo convertido al formato de la plantilla (.xlsx)",
                       excel_para_descargar(convertido, columnas_originales, {"Comparación": comparacion}),
                       "catalogo_convertido.xlsx", width="stretch")


def main():
    st.set_page_config(page_title="Validador de catálogo Shopify", page_icon="🛒", layout="wide")
    st.markdown(ESTILO, unsafe_allow_html=True)
    st.markdown('<div class="encabezado"><h1>🛒 Validador de catálogo para Shopify</h1>'
                '<p>Revisa la plantilla de carga masiva antes de subirla: encuentra errores, corrige lo seguro '
                'y entrega el archivo listo con su reporte.</p></div>', unsafe_allow_html=True)

    # ---------------- Barra lateral ----------------
    with st.sidebar:
        st.header("📁 Archivo a revisar")
        origen = st.radio("¿De dónde lo tomo?", ["Base de datos en GitHub", "Subir mi archivo"])
        if origen == "Subir mi archivo":
            subido = st.file_uploader("Plantilla de Shopify (.xlsx)", type=["xlsx"])
        url = st.text_input("Enlace del Excel", URL_PLANTILLA) if origen == "Base de datos en GitHub" else None

        st.header("💲 Fórmula de precio")
        st.caption("Supuestos editables. Precio = costo (USD) × tipo de cambio × factor × (1 + IVA)")
        tc = st.number_input("Tipo de cambio (USD → MXN)", min_value=1.0, value=TC_DEFAULT, step=0.10, format="%.3f")
        factor = st.number_input("Factor de margen", min_value=0.1, value=FACTOR_DEFAULT, step=0.05, format="%.2f")
        iva = st.number_input("IVA (%)", min_value=0.0, max_value=50.0, value=IVA_DEFAULT, step=1.0)
        tolerancia = st.number_input("Tolerancia (± %)", min_value=0.5, max_value=20.0, value=TOLERANCIA_DEFAULT, step=0.5)
        multiplicador = tc * factor * (1 + iva / 100)

        st.header("🧹 Correcciones automáticas")
        opciones = {
            "espacios": st.checkbox("Quitar espacios de más", True),
            "mayusculas": st.checkbox("MAYÚSCULAS en Status, Marca, Tipo…", True),
            "opciones": st.checkbox("Unificar nombres de opción (COLOR, MEDIDAS)", True),
            "decimales": st.checkbox("Precios y costos a 2 decimales", True),
            "typos": st.checkbox("Corregir typos conocidos", True),
            "guiones": st.checkbox("Unificar guiones en el título", True),
        }
        with st.expander("✏️ Lista de typos"):
            tabla_typos = st.data_editor(pd.DataFrame(list(TYPOS.items()), columns=["Incorrecto", "Correcto"]),
                                         num_rows="dynamic", width="stretch")
        typos = {a: b for a, b in tabla_typos.values if isinstance(a, str) and a}

        st.header("⏱️ Ahorro de tiempo")
        segundos = st.number_input("Segundos de revisión manual por fila (supuesto)", min_value=1,
                                   value=SEGUNDOS_POR_FILA, step=5)

    # ---------------- Lectura ----------------
    if origen == "Subir mi archivo" and subido is None:
        st.info("👈 Sube tu plantilla en la barra lateral para empezar.")
        st.stop()
    try:
        hojas = leer_excel(subido if origen == "Subir mi archivo" else url)
    except Exception as error:
        st.error(f"No pude leer el archivo: {error}")
        st.stop()

    if HOJA_PRODUCTOS not in hojas:
        st.error(f"El archivo no tiene la hoja '{HOJA_PRODUCTOS}'. Hojas encontradas: {', '.join(hojas)}")
        st.stop()
    faltan = [h for h in ["Tipos", "Categorias", "Unidades de medida"] if h not in hojas]
    if faltan:
        st.error(f"Faltan las hojas de referencia: {', '.join(faltan)}")
        st.stop()

    original = hojas[HOJA_PRODUCTOS]
    columnas_originales = list(original.columns)
    df = preparar_productos(original)
    ref = leer_referencias(hojas)

    # ---------------- Proceso ----------------
    inicio = time.time()
    inc_antes = validar(df, ref, multiplicador, tolerancia)
    corregido, cambios = estandarizar(df, opciones, typos)
    inc_despues = validar(corregido, ref, multiplicador, tolerancia)
    segundos_auto = time.time() - inicio

    filas = len(df)
    criticas = (inc_despues["severidad"] == "Crítico").sum()
    advertencias = (inc_despues["severidad"] == "Advertencia").sum()
    filas_ok = 100 * (1 - inc_despues["fila_excel"].nunique() / filas)
    horas_manual = filas * segundos / 3600

    # ---------------- Tarjetas ----------------
    c = st.columns(5)
    tarjeta(c[0], "Filas revisadas", f"{filas:,}",
            f"{df['Handle'].dropna().nunique():,} productos · {df['Variant SKU'].notna().sum():,} variantes", "azul")
    tarjeta(c[1], "Críticas", f"{criticas:,}", "impiden una carga correcta", "rojo")
    tarjeta(c[2], "Advertencias", f"{advertencias:,}",
            f"antes: {(inc_antes['severidad'] == 'Advertencia').sum():,}", "ambar")
    tarjeta(c[3], "Correcciones automáticas", f"{len(cambios):,}", "cada una anotada", "verde")
    tarjeta(c[4], "Tiempo ahorrado", f"{horas_manual:.1f} h",
            f"manual ({segundos}s/fila) vs {segundos_auto:.1f} s aquí", "verde")
    st.write("")

    pestanas = st.tabs(["📊 Resumen", "⚠️ Incidencias", "🧹 Cambios aplicados", "💲 Precios",
                        "📦 Catálogo de proveedor", "⬇️ Descargas"])

    with pestanas[0]:
        explica("<b>Cómo leer este tablero:</b> rojo = <b>crítico</b> (hay que corregirlo antes de subir), "
                "ámbar = <b>advertencia</b> (se sube, pero con un error visible), gris = <b>info</b> (para revisar). "
                f"Hoy, el <b>{filas_ok:.0f}%</b> de las filas no tiene ningún problema.")
        a, b = st.columns(2)
        a.pyplot(grafica_reglas(inc_despues), width="stretch")
        b.pyplot(grafica_antes_despues(inc_antes, inc_despues), width="stretch")
        a, b = st.columns(2)
        a.pyplot(grafica_factor(corregido, multiplicador, tolerancia), width="stretch")
        b.pyplot(grafica_marcas(corregido, inc_despues), width="stretch")

    with pestanas[1]:
        explica("Cada problema trae la <b>fila de Excel</b> donde está y una <b>sugerencia</b>. "
                "Los duplicados, vacíos y precios mal <b>no se corrigen solos</b>: requieren que alguien decida.")
        f1, f2, f3 = st.columns([1, 2, 2])
        severidad = f1.multiselect("Severidad", list(COLORES), default=list(COLORES))
        reglas = f2.multiselect("Regla", sorted(inc_despues["regla"].unique()))
        buscar = f3.text_input("Buscar (Handle, SKU, texto)")
        vista = inc_despues[inc_despues["severidad"].isin(severidad)]
        if reglas:
            vista = vista[vista["regla"].isin(reglas)]
        if buscar:
            vista = vista[vista.astype(str).apply(lambda col: col.str.contains(buscar, case=False, regex=False)).any(axis=1)]
        st.caption(f"Mostrando {len(vista):,} de {len(inc_despues):,} incidencias")
        st.dataframe(vista, width="stretch", hide_index=True, height=480)

    with pestanas[2]:
        explica("Estas correcciones son <b>seguras</b>: no cambian el significado del dato, solo su formato. "
                "Cada una guarda el valor de <b>antes</b> y el de <b>después</b>.")
        if len(cambios):
            st.dataframe(cambios.groupby("cambio").size().rename("Cambios").reset_index(),
                         width="content", hide_index=True)
            st.dataframe(cambios.astype(str), width="stretch", hide_index=True, height=420)
        else:
            st.info("Con las opciones elegidas no hubo nada que corregir.")

    with pestanas[3]:
        explica(f"<b>Fórmula:</b> precio = costo × {tc:.3f} (tipo de cambio) × {factor:.2f} (factor) × "
                f"{1 + iva / 100:.2f} (IVA) = <b>costo × {multiplicador:.2f}</b>. "
                "Los valores son supuestos: cámbialos en la barra lateral y todo se recalcula.")
        muestra = corregido[columna_numero(corregido["variant cost"]).fillna(0) > 0].head(5)
        vista_precio = pd.DataFrame({
            "SKU": muestra["Variant SKU"], "Marca": muestra["Vendor"], "Costo (USD)": muestra["variant cost"],
            "Precio actual": muestra["variant price"],
            "Precio con fórmula": (columna_numero(muestra["variant cost"]) * multiplicador).round(2),
        })
        st.markdown("**Vista previa (5 productos)**")
        st.dataframe(vista_precio, width="stretch", hide_index=True)
        st.markdown("**¿La fórmula reproduce los precios que ya están en Shopify?**")
        st.dataframe(factor_por_marca(df, multiplicador, tolerancia), width="stretch", hide_index=True)
        explica("Con los valores por defecto, la fórmula coincide con <b>FYNE AUDIO</b> y <b>McINTOSH</b>. "
                "Las demás marcas tienen su propio factor, siempre el mismo dentro de la marca: es una política "
                "de precios por marca, no un error. Los errores reales son los productos que se salen del "
                "factor de su propia marca.")

    with pestanas[4]:
        explica("Convierte el catálogo del proveedor al formato de la plantilla, calcula el precio con la "
                "fórmula y lo <b>compara contra lo que ya está en Shopify</b> por SKU.")
        seccion_catalogo(df, columnas_originales, multiplicador)

    with pestanas[5]:
        explica("El Excel trae 4 hojas: <b>Productos Mirna</b> (corregida y lista para importar, con las mismas "
                "columnas), <b>Resumen</b>, <b>Incidencias</b> y <b>Cambios aplicados</b>.")
        resumen = pd.DataFrame({
            "Indicador": ["Filas revisadas", "Incidencias críticas", "Advertencias", "Info",
                          "Correcciones automáticas", "% de filas sin problemas", "Fórmula de precio",
                          "Revisión manual estimada (h)", "Tiempo automático (s)"],
            "Valor": [filas, criticas, advertencias, (inc_despues["severidad"] == "Info").sum(), len(cambios),
                      f"{filas_ok:.1f}%", f"costo × {tc} × {factor} × {1 + iva / 100:.2f}",
                      round(horas_manual, 1), round(segundos_auto, 1)],
        })
        d1, d2, d3 = st.columns(3)
        d1.download_button("⬇️ Excel corregido + reporte",
                           excel_para_descargar(corregido, columnas_originales, {"Resumen": resumen,
                                                "Incidencias": inc_despues, "Cambios aplicados": cambios}),
                           "productos_corregido.xlsx", width="stretch", type="primary")
        d2.download_button("⬇️ CSV corregido", corregido[columnas_originales].to_csv(index=False).encode("utf-8-sig"),
                           "productos_corregido.csv", "text/csv", width="stretch")
        d3.download_button("⬇️ CSV de incidencias", inc_despues.to_csv(index=False).encode("utf-8-sig"),
                           "incidencias.csv", "text/csv", width="stretch")
        st.dataframe(resumen.astype(str), width="stretch", hide_index=True)


if __name__ == "__main__":
    main()
