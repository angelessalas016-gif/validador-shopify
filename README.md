# 🛒 Validador de catálogo para Shopify

**Proyecto final, Análisis de datos (Opción B: automatización de una actividad laboral)**

## El problema
En la empresa, los productos se suben a Shopify con una plantilla de Excel (hoja *Productos Mirna*). Los catálogos de los proveedores llegan en PDF o Excel, se capturan a mano y se revisan a ojo. Así se cuelan filas repetidas, datos vacíos, precios mal calculados y formatos distintos.

## La solución
Una página web hecha con **Streamlit** que:

1. **Lee** la plantilla directo desde GitHub con `pd.read_excel(url)`, o un archivo que subas.
2. **Revisa** cada fila con 5 grupos de reglas: duplicados, campos vacíos, precios, formato y catálogo.
3. **Corrige solo lo seguro** (mayúsculas, espacios, decimales, typos) y anota cada cambio con su valor de antes y después.
4. **Calcula precios** con la fórmula `costo × tipo de cambio × factor × (1 + IVA)`; los tres valores se pueden cambiar.
5. **Convierte el catálogo del proveedor** (FYNE) al formato de la plantilla y lo compara con Shopify.
6. **Muestra gráficas** y permite **descargar** el Excel corregido con su reporte.

## Archivos
| Archivo | Para qué sirve |
|---|---|
| `app.py` | La aplicación completa (lectura, reglas, correcciones, gráficas e interfaz) |
| `requirements.txt` | Librerías que instala Streamlit Cloud |
| `data/FYNE_NOVIEMBRE_2026.xlsx` | Catálogo del proveedor FYNE (convertido del PDF) |
| `notebooks/proyecto_final_automatizacion.ipynb` | Notebook de Colab con el análisis paso a paso, explicado |

## Correr la app
- **En internet:** share.streamlit.io → *Create app* → este repositorio, rama `main`, archivo `app.py`.
- **En tu computadora:** `pip install -r requirements.txt` y luego `streamlit run app.py`.

## Supuestos (se cambian en la barra lateral de la app)
- **Tipo de cambio:** 19.704. **Factor:** 2.00. **IVA:** 16 %. Con estos valores, la fórmula reproduce exactamente los precios de FYNE en Shopify (costo × 45.71).
- **Revisión manual:** 30 segundos por fila, para estimar el tiempo ahorrado.

Datos: plantilla en https://github.com/Joseeduardoacgarcia/BASE-DATOS-PROYECTO y catálogo FYNE de noviembre 2026.
