# Validador DTE Hacienda SV

Portal web para subir un ZIP con archivos JSON de DTE, consultar la página pública de Hacienda y generar un Excel con el resultado.

## Qué valida

- Estado de DTE: `Transmitido Satisfactoriamente`
- Código de Generación
- Sello de Recepción
- Número de Control

## Desplegar en VPS con Docker

Requisitos:

- Git
- Docker Engine
- Docker Compose v2

```bash
git clone https://github.com/iora2450/validardte.git
cd validardte
docker compose up -d --build
```

Abrir:

```text
http://IP-DE-TU-VPS:8095
```

Verificar el servicio:

```bash
docker compose ps
curl http://localhost:8095/health
```

## Actualizar el VPS

Desde la carpeta del proyecto:

```bash
git pull origin main
docker compose up -d --build
```

Ver logs:

```bash
docker compose logs -f --tail=100
```

## Estructura

```text
app/
  main.py
  validator.py
  static/
  templates/
data/
  uploads/
  jobs/
  reportes/
Dockerfile
docker-compose.yml
requirements.txt
```

## Notas

Los ZIP, JSON procesados y reportes Excel se guardan en `data/` y no se suben a GitHub.
Si el portal de Hacienda cambia diseño, puede requerir ajustar el selector del botón.
Si Hacienda coloca captcha o limita consultas, el proceso puede requerir modo manual o control de velocidad.
