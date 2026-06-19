import os
import uuid
import shutil
from pathlib import Path

from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from app.validator import procesar_zip


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
JOBS_DIR = DATA_DIR / "jobs"
REPORTES_DIR = DATA_DIR / "reportes"

MAX_ZIP_MB = int(os.getenv("MAX_ZIP_MB", "50"))

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
JOBS_DIR.mkdir(parents=True, exist_ok=True)
REPORTES_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Validador DTE Hacienda SV",
    description="Sube un ZIP con JSON DTE y descarga un Excel de validación.",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

RESULTADOS_MEMORIA = {}


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/validar")
async def validar_zip(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Solo se permiten archivos .zip")

    contenido = await file.read()
    max_bytes = MAX_ZIP_MB * 1024 * 1024

    if len(contenido) > max_bytes:
        raise HTTPException(status_code=400, detail=f"El ZIP supera el límite de {MAX_ZIP_MB} MB")

    job_id = uuid.uuid4().hex
    zip_path = UPLOADS_DIR / f"{job_id}.zip"

    with open(zip_path, "wb") as f:
        f.write(contenido)

    try:
        resultado = await run_in_threadpool(
            procesar_zip,
            job_id,
            zip_path,
            JOBS_DIR,
            REPORTES_DIR,
        )
        RESULTADOS_MEMORIA[job_id] = resultado

        return JSONResponse({
            "ok": True,
            "job_id": job_id,
            "total": resultado["total"],
            "correctos": resultado["correctos"],
            "fallidos": resultado["fallidos"],
            "errores": resultado["errores"],
            "download_url": f"/descargar/{job_id}",
            "resultados": resultado["resultados"],
        })

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/descargar/{job_id}")
def descargar(job_id: str):
    reporte_path = REPORTES_DIR / f"reporte_validacion_{job_id}.xlsx"

    if not reporte_path.exists():
        raise HTTPException(status_code=404, detail="Reporte no encontrado")

    return FileResponse(
        path=str(reporte_path),
        filename=f"reporte_validacion_{job_id}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
