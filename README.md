# CEE — Plataforma de Inteligencia Competitiva (PUCP & Cibertec)

Plataforma analítica desarrollada en **Django + PostgreSQL + Pydantic + Apache ECharts v5** para monitorear, normalizar y comparar la oferta de cursos de educación continua de **PUCP** y **Cibertec**.

## Requisitos previos e instalación

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python manage.py migrate
```

Variables requeridas en `.env`:
```env
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASSWORD=tu_password
DB_NAME=ceebi
```

## Comando CLI de Extracción (`scrape_courses`)

```powershell
# Validación rápida con Pydantic sin escribir en PostgreSQL (Dry-Run)
python manage.py scrape_courses --source all --limit 5 --dry-run

# Carga de prueba rápida controlada (marca ejecución como PRUEBA y omite alertas por correo)
python manage.py scrape_courses --source all --limit 15

# Extracción completa por institución o global
python manage.py scrape_courses --source pucp
python manage.py scrape_courses --source cibertec
python manage.py scrape_courses --source all
```

## Ejecución del Servidor Web

```powershell
python manage.py runserver
```

- **Dashboards públicos (sin autenticación):** `http://127.0.0.1:8000/`
- **Acceso equipo interno:** `http://127.0.0.1:8000/usuarios/login/`
  - Operador: `operador` / `CeeOperador2026!` (configura fuentes activas, lanza scraping manual y supervisa corridas)
  - Desarrollador: `desarrollador` / `CeeDev2026!` (recibe alertas técnicas automáticas por correo en corridas no-PRUEBA)
- **Django Admin:** `http://127.0.0.1:8000/admin/`
