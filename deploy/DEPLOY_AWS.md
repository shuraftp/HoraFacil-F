# Despliegue de HoraFácil en AWS

Arquitectura:

```
Usuario ──HTTPS──► EC2 (Ubuntu) : Nginx ──► Gunicorn ──► Django
                                                     │
                                                     ▼
                                       Amazon RDS for MySQL (privada)
```

- **EC2**: servidor Ubuntu 24.04 con Nginx + Gunicorn.
- **RDS MySQL 8**: base de datos administrada (copias automáticas).
- Archivos estáticos (CSS/JS): los sirve Nginx desde `staticfiles/`.

---

## 1. Crear la base de datos (Amazon RDS)

1. Consola AWS → **RDS** → *Create database*.
2. Motor **MySQL 8.0**, plantilla *Free tier* (o *Production*).
3. Identificador: `horafacil-db`. Usuario maestro: `admin` y una contraseña segura.
4. Instancia `db.t3.micro` / `db.t4g.micro`, 20 GB.
5. **Public access: No**. Crea un *security group* nuevo, por ejemplo `horafacil-rds-sg`.
6. En *Additional configuration* → *Initial database name*: `horafacil`.
7. Al terminar, copia el **endpoint** (ej. `horafacil-db.xxxx.us-east-1.rds.amazonaws.com`).

## 2. Crear el servidor (EC2)

1. **EC2** → *Launch instance* → **Ubuntu Server 24.04 LTS**, tipo `t3.micro` o `t2.micro`.
2. Crea o elige un *key pair* (.pem) para conectarte por SSH.
3. Security group `horafacil-web-sg` con reglas de entrada:
   - SSH (22) solo desde **tu IP**
   - HTTP (80) y HTTPS (443) desde `0.0.0.0/0`
4. (Recomendado) Asigna una **Elastic IP** a la instancia.
5. Vuelve al security group de RDS (`horafacil-rds-sg`) y agrega una regla de entrada:
   **MySQL/Aurora (3306)** con origen = `horafacil-web-sg`. Así solo el EC2 puede llegar a la BD.

## 3. Preparar el servidor

```bash
ssh -i tu-llave.pem ubuntu@TU_IP_ELASTICA

sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-venv python3-pip nginx git mysql-client
```

Prueba la conexión a RDS:

```bash
mysql -h TU_ENDPOINT_RDS -u admin -p
```

Dentro de MySQL crea un usuario propio para la aplicación (mejor que usar `admin`):

```sql
CREATE DATABASE IF NOT EXISTS horafacil CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'horafacil'@'%' IDENTIFIED BY 'UNA_CLAVE_SEGURA';
GRANT ALL PRIVILEGES ON horafacil.* TO 'horafacil'@'%';
FLUSH PRIVILEGES;
EXIT;
```

## 4. Subir el código e instalar

```bash
cd /home/ubuntu
git clone https://github.com/TU_USUARIO/HoraFacil.git   # o súbelo con scp
cd HoraFacil
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env
```

Valores de `.env` en producción:

```ini
DJANGO_SECRET_KEY=<genera una con el comando de abajo>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=TU_IP_ELASTICA,tudominio.cl,www.tudominio.cl
DJANGO_CSRF_TRUSTED_ORIGINS=http://TU_IP_ELASTICA,https://tudominio.cl,https://www.tudominio.cl
DJANGO_SECURE_COOKIES=False
TIME_ZONE=America/Santiago
DB_ENGINE=mysql
DB_NAME=horafacil
DB_USER=horafacil
DB_PASSWORD=UNA_CLAVE_SEGURA
DB_HOST=TU_ENDPOINT_RDS
DB_PORT=3306
```

Generar la `SECRET_KEY`:

```bash
.venv/bin/python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

Migrar, crear al administrador y recolectar estáticos:

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser        # será el jefe/administrador
.venv/bin/python manage.py collectstatic --noinput
# Opcional, solo para una demo: .venv/bin/python manage.py cargar_demo
```

> El superusuario entra automáticamente al **Panel de administración**. Desde ahí crea los barberos.

## 5. Gunicorn como servicio

```bash
sudo cp deploy/gunicorn.service /etc/systemd/system/horafacil.service
sudo systemctl daemon-reload
sudo systemctl enable --now horafacil
sudo systemctl status horafacil
```

Para que Nginx (usuario `www-data`) pueda leer `staticfiles/` dentro de `/home/ubuntu`:

```bash
chmod 755 /home/ubuntu
```

## 6. Nginx

```bash
sudo cp deploy/nginx_horafacil.conf /etc/nginx/sites-available/horafacil
sudo nano /etc/nginx/sites-available/horafacil     # reemplaza TU_DOMINIO_O_IP
sudo ln -s /etc/nginx/sites-available/horafacil /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

Abre `http://TU_IP_ELASTICA` en el navegador. 🎉

## 7. HTTPS (cuando tengas dominio)

1. En tu proveedor de dominio (o **Route 53**) crea un registro **A** que apunte a la Elastic IP.
2. Instala el certificado gratuito de Let's Encrypt:

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d tudominio.cl -d www.tudominio.cl
```

3. En `.env` pon `DJANGO_SECURE_COOKIES=True` y reinicia: `sudo systemctl restart horafacil`.

## 8. Actualizar la aplicación (Ubuntu)

```bash
cd /home/ubuntu/HoraFacil
bash deploy/actualizar.sh
```

## 9. Servidor EC2 con Windows Server

Los pasos 3 a 8 son para Ubuntu. Si la instancia EC2 es **Windows Server**, la administración se hace así.

### Conectarse

1. Consola AWS → **EC2** → *Instancias* → selecciona la instancia → **Conectar** → pestaña *Cliente RDP*.
2. Descarga el archivo de escritorio remoto y usa *Obtener contraseña* (necesita la llave `.pem`) para el usuario `Administrator`.
3. El security group debe permitir **RDP (3389)** solo desde tu IP.

Dentro del escritorio remoto: menú **Inicio** → escribe `PowerShell` → ábrelo.

### Rutas en este servidor

| | Ubuntu (guía) | Windows (este servidor) |
|---|---|---|
| Carpeta del proyecto | `/home/ubuntu/HoraFacil` | `C:\Apps\HoraFacil` |
| Python del proyecto | `.venv/bin/python` | `.\.venv\Scripts\python.exe` |
| Configuración | `.env` | `.env` (en la misma carpeta) |

Todos los comandos de abajo se ejecutan **dentro de la carpeta del proyecto**, donde está el `.env` con los datos de RDS:

```powershell
cd C:\Apps\HoraFacil
```

> ¿No sabes dónde quedó el proyecto? Búscalo con:
> `Get-ChildItem C:\ -Recurse -Filter manage.py -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\site-packages\\' } | Select-Object DirectoryName`

### Administradores y contraseñas

```powershell
# Crear un superusuario (entra al Panel del jefe y a /admin/)
.\.venv\Scripts\python.exe manage.py createsuperuser

# Cambiar la contraseña de un usuario
.\.venv\Scripts\python.exe manage.py changepassword NOMBRE_DE_USUARIO
```

- El **correo es obligatorio** y no se puede repetir entre usuarios; no hace falta que exista (la aplicación no envía correos).
- Mientras escribes la contraseña no se ve nada en pantalla: es normal.
- Los usuarios se guardan en RDS: no hace falta reiniciar nada.
- **No ejecutes `cargar_demo` en producción**: la contraseña de las cuentas demo está publicada en el repositorio. Si ya se ejecutó, cambia la contraseña de `jefe`, `carlos`, `diego`, `matias` y `cliente`.

### Generar la `SECRET_KEY`

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

Pégala en `.env` como `DJANGO_SECRET_KEY=...` (sin comillas). Debe ser distinta a la de cualquier otro equipo. Al cambiarla se cierran las sesiones abiertas.

### Actualizar la aplicación

`deploy/actualizar.sh` es para Linux y no funciona en Windows. Los pasos equivalentes:

1. **Traer el código nuevo.**
   - Si la carpeta tiene `.git` (se instaló con `git clone`): `git pull`
   - Si no lo tiene (se copió o se bajó como ZIP): descarga el ZIP nuevo desde GitHub y reemplaza los archivos, **sin borrar** `.env`, `.venv` ni `staticfiles`. Para no tener que hacer esto cada vez, conviene volver a instalar con `git clone` (requiere [Git para Windows](https://git-scm.com/download/win)).
2. Aplicar cambios:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
```

3. **Reiniciar el servidor web** para que cargue el código nuevo. Gunicorn no funciona en Windows, así que depende de cómo se esté sirviendo la aplicación en este servidor:
   <!-- Completar: servidor usado (Waitress, IIS, servicio de Windows, etc.) y cómo reiniciarlo. -->
   _Por completar por quien hizo la instalación._

### Problemas comunes en Windows

| Síntoma | Revisa |
|---|---|
| `No such file or directory: manage.py` | No estás en `C:\Apps\HoraFacil` (`cd C:\Apps\HoraFacil`) |
| `.venv\Scripts\python.exe` no se reconoce | El entorno virtual tiene otro nombre (`dir -Force` para verlo) |
| `Error: Este campo no puede estar vacío` en el correo | El correo es obligatorio: escribe uno con formato válido |
| `Can't connect to MySQL server` | `DB_HOST` en `.env` y la regla 3306 del security group de RDS (origen = security group de esta EC2) |

## Solución de problemas (Ubuntu)

| Síntoma | Revisa |
|---|---|
| 502 Bad Gateway | `sudo journalctl -u horafacil -n 50` (error de Django/Gunicorn) |
| `Can't connect to MySQL server` | Regla 3306 del security group de RDS y `DB_HOST` |
| 400 Bad Request | Falta el host en `DJANGO_ALLOWED_HOSTS` |
| CSRF verification failed | Falta el origen (con `http://` o `https://`) en `DJANGO_CSRF_TRUSTED_ORIGINS` |
| Sitio sin estilos | `collectstatic` y permisos de `/home/ubuntu` (`chmod 755`) |
