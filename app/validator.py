import json
import os
import shutil
import zipfile
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
TIEMPO_ESPERA_MS = int(os.getenv("TIEMPO_ESPERA_MS", "5000"))


def normalizar_texto(texto: Any) -> str:
    return " ".join(str(texto).split()).strip()


def normalizar_busqueda(texto: Any) -> str:
    return normalizar_texto(texto).lower()


def cargar_json(ruta: Path) -> Dict[str, Any]:
    with open(ruta, "r", encoding="utf-8") as archivo:
        return json.load(archivo)


def construir_url(data: Dict[str, Any]) -> str:
    identificacion = data["dteJson"]["identificacion"]

    ambiente = identificacion["ambiente"]
    codigo_generacion = identificacion["codigoGeneracion"]
    fecha_emision = identificacion["fecEmi"]

    return (
        "https://admin.factura.gob.sv/consultaPublica"
        f"?ambiente={ambiente}"
        f"&codGen={codigo_generacion}"
        f"&fechaEmi={fecha_emision}"
    )


def obtener_sello_recepcion(data: Dict[str, Any]) -> Optional[str]:
    posibles_rutas = [
        ["selloRecibido"],
        ["selloRecepcion"],
        ["respuestaMH", "selloRecibido"],
        ["respuestaMH", "selloRecepcion"],
        ["dteJson", "respuestaMH", "selloRecibido"],
        ["dteJson", "respuestaMH", "selloRecepcion"],
        ["dteJson", "identificacion", "selloRecibido"],
        ["dteJson", "identificacion", "selloRecepcion"],
    ]

    for ruta in posibles_rutas:
        valor = data
        try:
            for clave in ruta:
                valor = valor[clave]
            if valor:
                return str(valor)
        except Exception:
            continue

    return None


def buscar_sello_en_todo_el_json(data: Any) -> Optional[str]:
    """
    Búsqueda adicional por si el sello viene en una estructura distinta.
    Busca cadenas largas tipo sello de recepción.
    """
    encontrados = []

    def recorrer(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if "sello" in str(k).lower() and v:
                    encontrados.append(str(v))
                recorrer(v)
        elif isinstance(obj, list):
            for item in obj:
                recorrer(item)

    recorrer(data)

    return encontrados[0] if encontrados else None


def consultar_hacienda(page, url: str, codigo_generacion: str) -> str:
    print(f"Consultando Hacienda: {codigo_generacion}")
    page.goto(url, wait_until="networkidle", timeout=60000)

    try:
        page.get_by_role("button", name="Realizar búsqueda").click(timeout=7000)
    except PlaywrightTimeoutError:
        print("No se encontró botón Realizar búsqueda. Se leerá la página.")
    except Exception:
        print("No se pudo hacer clic. Se leerá la página.")

    page.wait_for_timeout(TIEMPO_ESPERA_MS)
    return page.locator("body").inner_text(timeout=30000)


def obtener_estado_dte(texto_portal: str) -> str:
    texto = normalizar_busqueda(texto_portal)

    if "invalidado" in texto:
        return "INVALIDADO"

    if "transmitido satisfactoriamente" in texto:
        return "TRANSMITIDO SATISFACTORIAMENTE"

    return "NO DETECTADO"


def existe_en_portal(valor: Any, texto_portal: str) -> bool:
    if valor is None:
        return False

    return normalizar_texto(valor) in normalizar_texto(texto_portal)


def validar_campos_requeridos(data: Dict[str, Any], texto_portal: str) -> Dict[str, Any]:
    identificacion = data["dteJson"]["identificacion"]

    codigo_generacion = identificacion.get("codigoGeneracion")
    numero_control = identificacion.get("numeroControl")
    sello_recepcion = obtener_sello_recepcion(data) or buscar_sello_en_todo_el_json(data)

    estado_detectado = obtener_estado_dte(texto_portal)

    errores = []
    advertencias = []

    if estado_detectado != "TRANSMITIDO SATISFACTORIAMENTE":
        errores.append(
            f"Estado de DTE incorrecto. Esperado: Transmitido Satisfactoriamente. Detectado: {estado_detectado}"
        )

    codigo_ok = existe_en_portal(codigo_generacion, texto_portal)
    if not codigo_ok:
        errores.append(f"Código de Generación no coincide o no fue encontrado. JSON: {codigo_generacion}")

    sello_ok = False
    if not sello_recepcion:
        advertencias.append("Sello de Recepción no se encontró en el JSON. No se pudo validar.")
    else:
        sello_ok = existe_en_portal(sello_recepcion, texto_portal)
        if not sello_ok:
            errores.append(f"Sello de Recepción no coincide o no fue encontrado. JSON: {sello_recepcion}")

    numero_ok = existe_en_portal(numero_control, texto_portal)
    if not numero_ok:
        errores.append(f"Número de Control no coincide o no fue encontrado. JSON: {numero_control}")

    return {
        "estado_detectado": estado_detectado,
        "codigo_generacion": codigo_generacion or "",
        "codigo_ok": codigo_ok,
        "sello_recepcion": sello_recepcion or "",
        "sello_ok": sello_ok,
        "numero_control": numero_control or "",
        "numero_ok": numero_ok,
        "errores": errores,
        "advertencias": advertencias,
    }


def extraer_zip(zip_path: Path, destino: Path) -> List[Path]:
    destino.mkdir(parents=True, exist_ok=True)

    archivos_json = []

    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        for member in zip_ref.infolist():
            nombre = member.filename

            if member.is_dir():
                continue

            # Evitar path traversal
            safe_name = Path(nombre).name

            # Ignorar metadatos creados automáticamente por macOS.
            if "__MACOSX" in Path(nombre).parts or safe_name.startswith("._"):
                continue

            if not safe_name.lower().endswith(".json"):
                continue

            salida = destino / safe_name

            if salida.exists():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                salida = destino / f"{salida.stem}_{stamp}{salida.suffix}"

            with zip_ref.open(member) as origen, open(salida, "wb") as target:
                shutil.copyfileobj(origen, target)

            archivos_json.append(salida)

    return archivos_json


def generar_excel(resultados: List[Dict[str, Any]], archivo_reporte: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Reporte Validacion"

    encabezados = [
        "Archivo",
        "Fecha Revisión",
        "Resultado",
        "Estado Detectado",
        "Código Generación",
        "Código OK",
        "Sello Recepción",
        "Sello OK",
        "Número Control",
        "Número OK",
        "Detalle",
        "URL",
    ]

    ws.append(encabezados)

    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r in resultados:
        ws.append([
            r["archivo"],
            r["fecha_revision"],
            r["resultado"],
            r["estado_detectado"],
            r["codigo_generacion"],
            r["codigo_ok"],
            r["sello_recepcion"],
            r["sello_ok"],
            r["numero_control"],
            r["numero_ok"],
            r["detalle"],
            r["url"],
        ])

    for row in range(2, ws.max_row + 1):
        resultado = ws.cell(row=row, column=3).value

        if resultado == "CORRECTO":
            fill = PatternFill("solid", fgColor="C6EFCE")
        elif resultado == "FALLIDO":
            fill = PatternFill("solid", fgColor="FFC7CE")
        else:
            fill = PatternFill("solid", fgColor="FFEB9C")

        for col in range(1, ws.max_column + 1):
            ws.cell(row=row, column=col).fill = fill
            ws.cell(row=row, column=col).alignment = Alignment(vertical="top", wrap_text=True)

    anchos = {
        "A": 45,
        "B": 22,
        "C": 15,
        "D": 34,
        "E": 42,
        "F": 12,
        "G": 45,
        "H": 12,
        "I": 40,
        "J": 12,
        "K": 80,
        "L": 90,
    }

    for columna, ancho in anchos.items():
        ws.column_dimensions[columna].width = ancho

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    archivo_reporte.parent.mkdir(parents=True, exist_ok=True)
    wb.save(archivo_reporte)


def procesar_json(page, ruta_json: Path, carpeta_revisados: Path, carpeta_error: Path) -> Dict[str, Any]:
    resultado = {
        "archivo": ruta_json.name,
        "fecha_revision": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "url": "",
        "estado_detectado": "",
        "codigo_generacion": "",
        "codigo_ok": "NO",
        "sello_recepcion": "",
        "sello_ok": "NO",
        "numero_control": "",
        "numero_ok": "NO",
        "resultado": "ERROR",
        "detalle": "",
    }

    try:
        data = cargar_json(ruta_json)
        codigo_generacion = data["dteJson"]["identificacion"]["codigoGeneracion"]
        url = construir_url(data)

        resultado["url"] = url

        texto_portal = consultar_hacienda(page, url, codigo_generacion)
        validacion = validar_campos_requeridos(data, texto_portal)

        resultado["estado_detectado"] = validacion["estado_detectado"]
        resultado["codigo_generacion"] = validacion["codigo_generacion"]
        resultado["codigo_ok"] = "SI" if validacion["codigo_ok"] else "NO"
        resultado["sello_recepcion"] = validacion["sello_recepcion"]
        resultado["sello_ok"] = "SI" if validacion["sello_ok"] else "NO"
        resultado["numero_control"] = validacion["numero_control"]
        resultado["numero_ok"] = "SI" if validacion["numero_ok"] else "NO"

        errores = validacion["errores"]
        advertencias = validacion["advertencias"]

        if errores:
            resultado["resultado"] = "FALLIDO"
            resultado["detalle"] = " | ".join(errores + advertencias)
            carpeta_error.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ruta_json), str(carpeta_error / ruta_json.name))
        else:
            resultado["resultado"] = "CORRECTO"
            resultado["detalle"] = "Validación correcta"
            if advertencias:
                resultado["detalle"] += " | Advertencias: " + " | ".join(advertencias)

            carpeta_revisados.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ruta_json), str(carpeta_revisados / ruta_json.name))

    except Exception as e:
        resultado["resultado"] = "ERROR"
        resultado["detalle"] = str(e)
        try:
            carpeta_error.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ruta_json), str(carpeta_error / ruta_json.name))
        except Exception:
            pass

    return resultado


def procesar_zip(job_id: str, zip_path: Path, base_jobs: Path, base_reportes: Path) -> Dict[str, Any]:
    job_dir = base_jobs / job_id
    pendientes = job_dir / "pendientes"
    revisados = job_dir / "revisados"
    con_error = job_dir / "con_error"

    archivos_json = extraer_zip(zip_path, pendientes)

    resultados = []

    if not archivos_json:
        resultados.append({
            "archivo": zip_path.name,
            "fecha_revision": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "url": "",
            "estado_detectado": "",
            "codigo_generacion": "",
            "codigo_ok": "NO",
            "sello_recepcion": "",
            "sello_ok": "NO",
            "numero_control": "",
            "numero_ok": "NO",
            "resultado": "ERROR",
            "detalle": "El ZIP no contiene archivos JSON.",
        })
    else:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=HEADLESS)
            page = browser.new_page()

            for ruta_json in sorted(archivos_json):
                resultados.append(procesar_json(page, ruta_json, revisados, con_error))

            browser.close()

    reporte_path = base_reportes / f"reporte_validacion_{job_id}.xlsx"
    generar_excel(resultados, reporte_path)

    total = len(resultados)
    correctos = sum(1 for r in resultados if r["resultado"] == "CORRECTO")
    fallidos = sum(1 for r in resultados if r["resultado"] == "FALLIDO")
    errores = sum(1 for r in resultados if r["resultado"] == "ERROR")

    return {
        "job_id": job_id,
        "total": total,
        "correctos": correctos,
        "fallidos": fallidos,
        "errores": errores,
        "reporte": str(reporte_path),
        "resultados": resultados,
    }
