# CEE — Plataforma de Inteligencia Competitiva (PUCP, Cibertec & UPC)

Plataforma analítica y operativa desarrollada en **Django 6.1 + PostgreSQL + Pydantic v2 + Playwright/httpx + Apache ECharts v5** para monitorear, normalizar, almacenar y comparar la oferta de cursos de educación continua de **PUCP**, **Cibertec** y **UPC**, con extracción verificada de brochures, notificaciones automáticas por correo electrónico al finalizar cada corrida y panel administrativo protegido para gestión de usuarios y destinatarios.

## 1. Requisitos previos e instalación

```powershell
# 1. Instalar dependencias Python
python -m pip install -r requirements.txt

# 2. Instalar navegador Chromium para Playwright (usado por Cibertec y UPC)
python -m playwright install chromium

# 3. Configurar variables de entorno copiando la plantilla
Copy-Item .env.example .env
# Editar .env con las credenciales reales de PostgreSQL y correo SMTP

# 4. Aplicar migraciones y datos semilla (instituciones, vistas BI y usuarios iniciales)
python manage.py migrate
```

Variables requeridas en `.env` (ver [.env.example](.env.example)):
- **PostgreSQL:** `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
- **Notificaciones por correo:** `nombre` (identificación del remitente), `Correo_prueba` (correo remitente), `pwd_prueba` (contraseña de aplicación de 16 caracteres) y `correoaenviar` (destinatario inicial de prueba).

## 2. Instrucciones para ejecutar las extracciones (`scrape_courses`)

Cada ejecución persistida procesa la fuente seleccionada, actualiza cursos/cohortes/brochures en PostgreSQL y envía automáticamente un reporte por correo electrónico a los **destinatarios activos** (si ocurre algún fallo en el servicio de correo, se registra en logs sin interrumpir el scraping):

```powershell
# Validación rápida con Pydantic sin escribir en PostgreSQL (Dry-Run)
python manage.py scrape_courses --source upc --limit 3 --dry-run
python manage.py scrape_courses --source all --limit 3 --dry-run

# Extracción controlada con persistencia y envío de notificación por correo
python manage.py scrape_courses --source upc --limit 5
python manage.py scrape_courses --source cibertec --limit 5
python manage.py scrape_courses --source pucp --limit 5

# Extracción completa por institución o global (las 3 fuentes)
python manage.py scrape_courses --source pucp
python manage.py scrape_courses --source cibertec
python manage.py scrape_courses --source upc
python manage.py scrape_courses --source all
```

También es posible lanzar corridas manuales en segundo plano desde la interfaz web en `/usuarios/operaciones/`.

## 3. Ejecución del Servidor Web y Paneles

```powershell
python manage.py runserver
```

- **Dashboards públicos interactivos (PUCP, Cibertec y UPC):** `http://127.0.0.1:8000/`
- **Inicio de sesión (admite usuario o correo electrónico):** `http://127.0.0.1:8000/usuarios/login/`
- **Panel Administrativo de Usuarios y Destinatarios:** `http://127.0.0.1:8000/usuarios/administracion/` (o `http://127.0.0.1:8000/panel/`)
  - **Administrador inicial:** `admin` (o `admin@cee.edu.pe`) / `CeeAdmin2026!`
  - Permite registrar, editar, eliminar y activar/desactivar destinatarios de notificaciones de extracción, así como visualizar quiénes recibirán los reportes.
- **Panel Operativo de Scraping:** `http://127.0.0.1:8000/usuarios/operaciones/`
  - Operador: `operador` / `CeeOperador2026!`
  - Desarrollador: `desarrollador` / `CeeDev2026!`
- **Django Admin:** `http://127.0.0.1:8000/admin/`

## 4. Ejecución de Pruebas Automatizadas

```powershell
python manage.py test
```
