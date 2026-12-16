# HoraFácil ✂️

Sistema web para agendar horas en una barbería o peluquería.
Hecho con **Django 5.2 (Python)**, **MySQL**, **Bootstrap 5 + CSS propio** y preparado para desplegarse en **AWS (EC2 + RDS)**.

## Funcionalidades por rol

| Rol | Puede hacer |
|---|---|
| **Cliente** | Registrarse e iniciar sesión · ver servicios (precio, duración, quién lo hace) · ver barberos con sus horarios · agendar una hora (solo se muestran horas realmente libres) · ver y cancelar sus citas |
| **Barbero** | Ver su agenda por día y por semana · ver el detalle de cada cita (servicio elegido, duración, precio, notas y datos de contacto del cliente) · confirmar, completar o cancelar citas |
| **Administrador / jefe** | Panel con resumen (citas de hoy, pendientes, ingresos del mes) · añadir, editar y desactivar barberos · definir el horario semanal de cada barbero y sus días libres · gestionar servicios · ver y filtrar todas las citas |

El administrador es cualquier usuario con rol `ADMIN` o un superusuario (`createsuperuser`).

## Estructura

```
HoraFacil/
├── horafacil/          Configuración del proyecto (settings, urls, wsgi)
├── usuarios/           Modelo Usuario con roles, registro, login y decorador rol_requerido
├── reservas/
│   ├── models.py       Servicio, Barbero, HorarioBarbero, DiaLibre, Cita
│   ├── disponibilidad.py  Cálculo de horas libres y creación segura de citas
│   ├── views.py        Vistas públicas y del cliente (+ API JSON de disponibilidad)
│   ├── views_barbero.py   Agenda y detalle de citas
│   ├── views_panel.py  Panel del administrador
│   └── management/commands/cargar_demo.py
├── templates/          Plantillas HTML (Bootstrap 5)
├── static/css/styles.css · static/js/agendar.js
└── deploy/             Gunicorn, Nginx, script de actualización y guía de AWS
```

## Instalación local (Windows)

Requisitos: Python 3.11+ y MySQL 8 (MySQL Community Server o XAMPP).

```powershell
cd HoraFacil
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # edita los datos de tu MySQL
```

### Crear la base de datos (SQLyog)

**1. Crear la conexión como administrador (`root`)**

En SQLyog ve a *File → New Connection…* (`Ctrl+N`), pulsa **New…**, ponle un nombre (por ejemplo `HoraFacil - root`) y en la pestaña **MySQL** completa los campos:

| Campo | Valor |
|---|---|
| MySQL Host Address | `127.0.0.1` (o `localhost`) |
| Username | `root` |
| Password | la clave de `root` que pusiste al instalar MySQL (en XAMPP suele estar vacía). Marca *Save Password* si quieres que la recuerde |
| Port | `3306` |
| Database(s) | déjalo **vacío** (así ves todas las bases; `horafacil` aún no existe) |

Pulsa **Test Connection**; si muestra la versión de MySQL, pulsa **Connect**.

> **Error 1045 `Access denied for user 'root'@'localhost' (using password: NO)`**: dejaste *Password* vacío pero `root` sí tiene clave. Escribe la clave que elegiste al instalar MySQL/MariaDB. Si es `(using password: YES)`, la clave es incorrecta.

**2. Ejecutar el script que crea la base y el usuario**

En el editor de consultas (*Query*; si no está abierto: *File → New Query Editor*, `Ctrl+T`) pega el siguiente código y ejecútalo **completo** con el botón *Execute All Queries* (el de las dos flechas ▶▶ de la barra de herramientas). El botón de una sola flecha ejecuta solo la consulta donde está el cursor.

```sql
-- Base de datos con soporte completo de caracteres (tildes, ñ, emojis)
CREATE DATABASE IF NOT EXISTS horafacil
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

-- Usuario que usará Django (cambia la clave)
CREATE USER IF NOT EXISTS 'horafacil'@'localhost' IDENTIFIED BY 'cambia-esta-clave';

-- Permisos sobre la base de la aplicación
GRANT ALL PRIVILEGES ON horafacil.* TO 'horafacil'@'localhost';

-- Necesario solo para ejecutar las pruebas (Django crea la BD test_horafacil)
GRANT ALL PRIVILEGES ON test_horafacil.* TO 'horafacil'@'localhost';

FLUSH PRIVILEGES;
```

No crees tablas a mano: las crea Django con `python manage.py migrate`.

**3. (Opcional) Conexión con el usuario de la aplicación**

Para revisar los datos con el mismo usuario que usa Django, crea otra conexión (nombre: `HoraFacil`):

| Campo | Valor |
|---|---|
| MySQL Host Address | `127.0.0.1` |
| Username | `horafacil` |
| Password | la clave que pusiste en `IDENTIFIED BY` |
| Port | `3306` |
| Database(s) | `horafacil` |

Después de ejecutar el script, pulsa `F5` (Refresh) en el panel izquierdo de la conexión `root` para ver la base `horafacil`.

**4. Poner los mismos datos en `.env`**

```ini
DB_ENGINE=mysql
DB_NAME=horafacil
DB_USER=horafacil
DB_PASSWORD=cambia-esta-clave   # la misma clave del script
DB_HOST=127.0.0.1
DB_PORT=3306
```

> Si prefieres la consola en vez de SQLyog: `mysql -u root -p` y pega el mismo script.

Luego:

```powershell
python manage.py migrate
python manage.py cargar_demo        # datos de ejemplo (opcional)
python manage.py createsuperuser    # tu propia cuenta de administrador
python manage.py runserver
```

Abre http://127.0.0.1:8000

> ¿Sin MySQL a mano? Pon `DB_ENGINE=sqlite` en `.env` para probar rápido. En producción usa siempre MySQL.

### Cuentas de demostración (`cargar_demo`)

Contraseña de todas: **HoraFacil2026**

| Usuario | Rol |
|---|---|
| `jefe` | Administrador |
| `carlos`, `diego`, `matias` | Barberos (lunes a sábado) |
| `cliente` | Cliente |

## Pruebas

```powershell
python manage.py test
```

Cubren el cálculo de disponibilidad (solapamientos, días libres, cancelaciones, doble reserva) y el acceso por rol.

## Reglas de agendamiento

- Las horas se ofrecen cada 30 minutos dentro del horario del barbero (`INTERVALO_MINUTOS`).
- Una hora se ofrece solo si el servicio completo cabe antes del cierre y no choca con otra cita.
- Se puede agendar con hasta 60 días de anticipación (`DIAS_MAXIMOS_RESERVA`).
- Al confirmar, la disponibilidad se vuelve a verificar dentro de una transacción con bloqueo de fila, así dos clientes no pueden tomar la misma hora.
- Estados de una cita: Pendiente → Confirmada → Completada (o Cancelada).

## Despliegue en AWS

Guía paso a paso en [deploy/DEPLOY_AWS.md](deploy/DEPLOY_AWS.md): RDS MySQL, EC2 con Nginx + Gunicorn, HTTPS con Let's Encrypt y actualización.
