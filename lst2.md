
Se completaron todas las pruebas e integraciones solicitadas en `ampliacion.md`. El sistema cuenta ahora con las tres fuentes operativas (**PUCP**, **Cibertec** y **UPC**), extracción verificada de brochures para UPC, envío resiliente de reportes SMTP al finalizar cada extracción y un panel administrativo protegido para gestionar usuarios y destinatarios.

---

### 1. Resumen de Implementación y Archivos Clave

- **Scraper de UPC y Brochures:**
  - [scraper.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/institutions/upc/scraper.py): Implementa `UpcScraper(BaseInstitutionScraper)` reutilizando la arquitectura Playwright + BeautifulSoup4 de Cibertec, adaptada a las particularidades de UPC (descarte del banner promocional de tarjeta como categoría, soporte de pestañas dinámicas `Módulo N` / `Curso N` / `Unidad N`, duraciones en meses/semanas/días, inicios `"A Tu Ritmo"` y modalidades híbridas).
  - **Extracción y validación de brochures:** Integrada en `_extraer_detalle_curso`; detecta enlaces directos o completa el modal de brochure capturando simultáneamente eventos `Download` o `Popup`, verifica que la URL responda con estado HTTP válido (`200..399`) mediante petición `GET` con rango parcial (`Range: bytes=0-1023`) y asocia el enlace a cada cohorte del curso.
  - **Normalizador, Contratos, Persistencia y Dashboards:** Actualizados [contracts.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/engine/contracts.py), [normalizer.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/engine/normalizer.py), [persistence.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/engine/persistence.py), [models.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/models.py), [scrape_courses.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/management/commands/scrape_courses.py), [views.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/analytics/views.py), [dashboards.html](file:///C:/Users/diego/PycharmProjects/CEEbi/templates/analytics/dashboards.html) y [dashboards.js](file:///C:/Users/diego/PycharmProjects/CEEbi/static/js/dashboards.js).
- **Notificaciones por Correo Electrónico (y corrección técnica detectada):**
  - *Corrección documentada en [settings.py](file:///C:/Users/diego/PycharmProjects/CEEbi/config/settings.py):* En Django 6.1, `MAILERS['default']` exige pasar los parámetros SMTP en minúsculas dentro de `'OPTIONS'` (`host`, `port`, `username`, `password`, `use_tls`, `timeout`); la versión previa colocaba claves en mayúsculas en la raíz del diccionario y omitía las variables del `.env` (`nombre`, `Correo_prueba`, `pwd_prueba`, `correoaenviar`). Se corrigió e integró la lectura dinámica desde `.env` (normalizando espacios en la contraseña de aplicación de 16 caracteres) sin exponer credenciales en código.
  - [notifier.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/engine/notifier.py): Agrega `notificar_resumen_extraccion` (invocada al cierre de `ejecutar_pipeline_scraping`), enviando únicamente a los destinatarios activos (`is_active=True` y `recibe_notificaciones=True`) el detalle de fuente(s), fecha/hora, duración, estado (`EXITOSA`, `PARCIAL` o `FALLIDA`), cursos/cohortes procesadas e incidencias. Cualquier error SMTP se captura y registra en logs sin afectar el scraping.
- **Panel Administrativo y Autenticación:**
  - [models.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/users/models.py), [backends.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/users/backends.py), [forms.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/users/forms.py), [views.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/users/views.py), [administracion.html](file:///C:/Users/diego/PycharmProjects/CEEbi/templates/users/administracion.html) y [editar_usuario.html](file:///C:/Users/diego/PycharmProjects/CEEbi/templates/users/editar_usuario.html):
    - Autenticación por **nombre de usuario o correo electrónico**, cierre de sesión, protección de rutas administrativas (`@login_required` + verificación de rol `ADMINISTRADOR` con `403 Forbidden` a otros roles), hash seguro PBKDF2-SHA256 y bloqueo contra reutilización de credenciales del correo remitente.
    - CRUD completo para registrar, editar, eliminar y activar/desactivar destinatarios, con sección dedicada que muestra qué usuarios recibirán las notificaciones.
- **Configuración y Documentación:**
  - [.env.example](file:///C:/Users/diego/PycharmProjects/CEEbi/.env.example) creado sin contraseñas reales y [README.md](file:///C:/Users/diego/PycharmProjects/CEEbi/README.md) actualizado.

---

### 2. Credenciales Iniciales del Panel Administrativo

- **URL de inicio de sesión:** `http://127.0.0.1:8000/usuarios/login/`
- **URL del Panel Administrativo:** `http://127.0.0.1:8000/usuarios/administracion/` (alias: `http://127.0.0.1:8000/panel/`)
- **Usuario / Correo del Administrador:** `admin` o `admin@cee.edu.pe`
- **Contraseña inicial:** `CeeAdmin2026!` *(almacenada con hash `pbkdf2_sha256`)*

*(Las cuentas operativas existentes `operador` y `desarrollador` se mantienen intactas).*

---

### 3. Instrucciones de Ejecución

```powershell
# Aplicar migraciones (ya ejecutadas en el entorno actual)
.\.venv\Scripts\python.exe manage.py migrate

# Levantar el servidor web (Dashboards, Panel Operativo y Panel Administrativo)
.\.venv\Scripts\python.exe manage.py runserver

# Validación rápida sin escritura en BD (Dry-Run)
.\.venv\Scripts\python.exe manage.py scrape_courses --source upc --limit 3 --dry-run

# Extracción con persistencia en PostgreSQL y notificación por correo a destinatarios activos
.\.venv\Scripts\python.exe manage.py scrape_courses --source upc --limit 5
.\.venv\Scripts\python.exe manage.py scrape_courses --source cibertec
.\.venv\Scripts\python.exe manage.py scrape_courses --source pucp
.\.venv\Scripts\python.exe manage.py scrape_courses --source all
```

---

### 4. Resultados de las Pruebas Realizadas

1. **Suite automatizada (`python manage.py test` — [scraping/tests.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/scraping/tests.py), [users/tests.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/users/tests.py), [analytics/tests.py](file:///C:/Users/diego/PycharmProjects/CEEbi/apps/analytics/tests.py)):**
   - **14/14 pruebas aprobadas (`OK`, 0 errores):** normalización y persistencia de UPC con brochures, integración en vistas BI/API, envío de correo exclusivamente a destinatarios activos, reporte de errores/incidencias, resiliencia ante caídas SMTP y flujo completo del panel administrativo (login con usuario/correo, logout, bloqueo de rutas sin credenciales o sin rol administrador, registro, edición, activación/desactivación y eliminación).
2. **Validación en vivo de fuentes existentes:**
   - **PUCP (`--source pucp --limit 2 --dry-run`):** `COMPLETADO` (2 cursos, 2 cohortes, 6 y 7 módulos, 0 incidencias).
   - **Cibertec (`--source cibertec --limit 2 --dry-run`):** `COMPLETADO` (2 cursos, 2 cohortes, 6 y 5 módulos, 0 incidencias).
3. **Extracción real persistida de UPC + Brochures + Correo SMTP (`--source upc --limit 5`):**
   - **Estado:** `COMPLETADO` (`Ejecución #3`, 5 cursos, 5 cohortes, 25 módulos en total, 0 incidencias).
   - **Brochures obtenidos y verificados vía HTTP (`200/206 application/pdf`):** 5/5 cursos (*Legislación laboral*, *Trade Marketing*, *BIM Management*, *Inteligencia Emocional*, *Negocio Inmobiliario y Contratos Principales*).
   - **Notificación SMTP real:** Enviada satisfactoriamente (`Notificaciones: 1`) usando las variables del `.env` hacia el destinatario de prueba activo.
   - **Catálogo activo en PostgreSQL / API `/api/mercado/`:** `32` cursos vigentes (`PUCP: 12`, `Cibertec: 15`, `UPC: 5`).


Se aplicaron exclusivamente los ajustes visuales definidos en [detalles.md](file:///C:/Users/diego/PycharmProjects/CEEbi/detalles.md), preservando intactos los colores de PUCP (`#a33ef2`), Cibertec (`#68e1bb`) y toda la estructura y funcionalidad existente:

1. **Color institucional de UPC (`#D50000`):**
   - [cee.css](file:///C:/Users/diego/PycharmProjects/CEEbi/static/css/cee.css): Actualizada la variable `--series-upc: #D50000;`, el punto indicador `.cee-dot-upc` y la insignia `.badge-upc` (`color: #D50000; background: rgba(213, 0, 0, 0.12);`).
   - [dashboards.js](file:///C:/Users/diego/PycharmProjects/CEEbi/static/js/dashboards.js): Configurado `COLORS_INST.upc = '#D50000'`, propagándose automáticamente a todos los gráficos donde interviene UPC (barras apiladas por categoría, barras por modalidad, mapa competitivo scatter/burbujas, evolución histórica de costo/hora, Gantt de cohortes, barras e historial de Benchmarking 1 vs. 1) e identificador KPI en Ficha de Curso.
   - [dashboards.html](file:///C:/Users/diego/PycharmProjects/CEEbi/templates/analytics/dashboards.html) y [operaciones.html](file:///C:/Users/diego/PycharmProjects/CEEbi/templates/users/operaciones.html): Leyenda (`UPC (#D50000)`), indicadores KPI y referencias de UPC en interfaz sincronizadas con `#D50000`.

2. **Favicon de la plataforma:**
   - Generados a partir del isotipo oficial de [CEE_logo.png](file:///C:/Users/diego/PycharmProjects/CEEbi/static/img/CEE_logo.png): [favicon.ico](file:///C:/Users/diego/PycharmProjects/CEEbi/static/img/favicon.ico) (multiresolución 16×16, 32×32 y 64×64), [favicon-32x32.png](file:///C:/Users/diego/PycharmProjects/CEEbi/static/img/favicon-32x32.png) y [favicon.png](file:///C:/Users/diego/PycharmProjects/CEEbi/static/img/favicon.png).
   - Enlazados en el `<head>` global de [base.html](file:///C:/Users/diego/PycharmProjects/CEEbi/templates/base.html) y expuesta la ruta raíz `/favicon.ico` en [urls.py](file:///C:/Users/diego/PycharmProjects/CEEbi/config/urls.py).