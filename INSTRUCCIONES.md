# Voto Seguro: cómo instalar, arrancar y usar el sistema

Este documento explica el proceso completo, paso a paso. Está escrito para **Fedora Linux**
con **MariaDB**. Para Mac, ver la sección 10. Para MySQL 8 en Linux, la sección 9.

| Si quieres... | Ve a |
|---|---|
| Instalar todo por primera vez en una computadora | Sección 2 |
| Abrir el sistema para votar (lo de todos los días) | Sección 3 |
| Preparar una elección para la presentación | Sección 4 |
| Ensayar sin tocar la base real | Sección 5 |
| Ver lo que se guardó en la base de datos | Sección 6 |
| Algo no funciona | Sección 8 |

---

## 1. Cómo está armado

El sistema tiene dos partes, y las dos tienen que estar encendidas para votar:

| Parte | Qué es | ¿Arranca sola? |
|---|---|---|
| **Base de datos** (MariaDB) | Guarda votantes, candidatos, elecciones, votos cifrados y la auditoría | **Sí.** Es un servicio de Fedora que arranca al encender la computadora |
| **Aplicación web** (`app.py`) | Las páginas de Votar, Urna, Escrutinio y Administración | **No.** Hay que abrirla con `python app.py` cada vez, y solo funciona mientras esa terminal esté abierta |

Si se cierra la aplicación, **los votos no se pierden**: están en la base de datos.

Hay dos bases de datos:

| Base | Para qué | Sitio web |
|---|---|---|
| `sistema_votacion` | La elección **real** | http://127.0.0.1:8000 |
| `sistema_votacion_prueba` | Ensayos y pruebas automáticas | http://127.0.0.1:8001 |

> ⚠️ En las dos bases los votos **no se pueden borrar ni modificar**, ni siquiera el
> administrador puede. Todo lo que se vote en la base real queda ahí para siempre.
> Para ensayar, usa siempre el sitio de prueba.

En la carpeta `datos/` del proyecto quedan las claves y las contraseñas. **No se sube a
GitHub y no se debe compartir:**

| Archivo | Contenido |
|---|---|
| `datos/claves/privada.pem` | Clave privada RSA del tribunal. **Sin ella no se pueden abrir los votos** |
| `datos/claves/secreto.key` | Clave de los sellos HMAC |
| `datos/bd.ini` | Contraseña del usuario `operador` de MySQL (la usa la app) |
| `datos/bd_admin.ini` | Contraseña del usuario `admin_votacion` de MySQL |
| `datos/usuario_prueba.txt` | Usuario y contraseña del tribunal en el sitio de prueba |

---

## 2. Instalación por primera vez

Esto se hace **una sola vez** por computadora. En la computadora de Salvador ya está hecho.

### 2.1 Instalar los programas

```bash
sudo dnf install mariadb-server python3 git
```

### 2.2 Encender MariaDB y hacer que arranque sola

```bash
sudo systemctl enable --now mariadb
```

Para comprobarlo:

```bash
systemctl is-active mariadb      # debe decir: active
systemctl is-enabled mariadb     # debe decir: enabled
```

### 2.3 Descargar el proyecto

```bash
cd "/home/Salvador/Escritorio/ESINTEC/Ciclo III/Criptografia/Unidad IV"
git clone https://github.com/Pablopalaci0s/voto-seguro.git voto-seguro
cd voto-seguro
```

Mientras el Pull Request #1 no se acepte en `main`, la versión con MySQL está en otra rama:

```bash
git switch base-de-datos-mysql
```

### 2.4 Preparar Python

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2.5 Crear las bases de datos

Corre los 3 bloques **en la misma terminal**, porque usan las variables del primero.

```bash
# 1. contraseñas al azar para los usuarios admin_votacion y operador de MySQL
CLAVE_ADMIN=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
CLAVE_OPERADOR=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
```

```bash
# 2. base real y base de prueba (pide la contraseña de sudo)
sed -e "s/CAMBIAR_CONTRASENA_ADMIN/$CLAVE_ADMIN/" -e "s/CAMBIAR_CONTRASENA_OPERADOR/$CLAVE_OPERADOR/" esquema.sql | sudo mariadb
sed -e "s/sistema_votacion/sistema_votacion_prueba/g" -e "s/votacion_claves/votacion_claves_prueba/g" esquema.sql | sudo mariadb
```

```bash
# 3. guardar las contraseñas en datos/ (solo tu usuario las puede leer)
mkdir -p datos
(umask 077
 printf '[mysql]\nhost = localhost\npuerto = 3306\nusuario = operador\ncontrasena = %s\nbase = sistema_votacion\n' "$CLAVE_OPERADOR" > datos/bd.ini
 printf '[mysql]\nhost = localhost\npuerto = 3306\nusuario = admin_votacion\ncontrasena = %s\nbase = sistema_votacion\n' "$CLAVE_ADMIN" > datos/bd_admin.ini)
```

Para comprobar que quedó bien:

```bash
sudo mariadb sistema_votacion -e "SHOW FULL TABLES;"
```

Deben salir 7 tablas (`BASE TABLE`) y 5 vistas (`VIEW`).

### 2.6 Crear el usuario del tribunal y la primera elección

```bash
.venv/bin/python cargar_datos.py
```

Pide:
- **Usuario** del tribunal, por ejemplo `salvador`;
- **Nombre completo**;
- **Contraseña** de al menos 12 caracteres, dos veces. No se ve al escribirla.

Después crea sola una elección abierta por 12 horas con los 4 candidatos, y registra
como votantes los 9 DUI de prueba (sección 7).

### 2.7 Comprobar que todo funciona

```bash
.venv/bin/python pruebas.py
```

La última línea debe decir `Pruebas aprobadas: 62 de 62`. Estas pruebas usan la base de
prueba, no la real.

---

## 3. Arrancar el sistema (cada vez que se vaya a usar)

### 3.1 Revisar que MariaDB esté encendida

Normalmente ya lo está, porque arranca con la computadora:

```bash
systemctl is-active mariadb
```

Si no dice `active`:

```bash
sudo systemctl start mariadb
```

### 3.2 Abrir la aplicación

**Sitio real** (base `sistema_votacion`):

```bash
cd "/home/Salvador/Escritorio/ESINTEC/Ciclo III/Criptografia/Unidad IV/voto-seguro"
.venv/bin/python app.py
```

Abre en el navegador **http://127.0.0.1:8000**.

**Sitio de prueba** (base `sistema_votacion_prueba`):

```bash
cd "/home/Salvador/Escritorio/ESINTEC/Ciclo III/Criptografia/Unidad IV/voto-seguro"
VOTO_BASE=sistema_votacion_prueba .venv/bin/python app.py
```

Abre en el navegador **http://127.0.0.1:8001**. En el encabezado aparece en rojo
*"Sitio de prueba · sistema_votacion_prueba"*.

Se pueden tener los dos abiertos a la vez, cada uno en su propia terminal.

> `.venv/bin/python app.py` hace lo mismo que `source .venv/bin/activate` seguido de
> `python app.py`. Se puede usar cualquiera de las dos formas.

### 3.3 Apagar la aplicación

En la terminal donde está corriendo, presiona **`Ctrl + C`**. Los datos se quedan
guardados en la base.

MariaDB no hace falta apagarla. Si se quiere apagar: `sudo systemctl stop mariadb`.

---

## 4. Preparar una elección para la presentación

`cargar_datos.py` crea una elección que **cierra sola a las 12 horas**. Si la presentación
es otro día, ese día hay que preparar una elección nueva. Con la app abierta
(sección 3.2):

1. **Finalizar la elección anterior**, si todavía está activa: ir a **Escrutinio**,
   escribir el usuario y la contraseña del tribunal y presionar *Finalizar votación*.
   Aparece una ventana del navegador para confirmar: hay que **aceptarla**, o el cierre
   no se envía.
2. **Crear la elección nueva:** en **Administración → Nueva elección**, escribir el
   nombre, la fecha y hora de inicio y la de cierre, más el usuario y la contraseña del
   tribunal.
3. **Registrar los candidatos:** en **Administración → Registrar candidato**, uno por
   uno, con nombre, cargo, partido y foto (opcional). Esto se hace **antes del primer
   voto**: con votos en la urna ya no se pueden agregar candidatos.
4. **Votantes:** los que ya están registrados sirven para todas las elecciones. Para
   agregar más: **Administración → Registrar votante**.

Durante la presentación:

| Paso | Dónde |
|---|---|
| Votar con un DUI registrado y mostrar el recorrido del voto (las 6 etapas) | **Votar** |
| Intentar votar otra vez con el mismo DUI, para mostrar que se rechaza | **Votar** |
| Mostrar las papeletas cifradas y verificar la integridad | **Urna electrónica** |
| Finalizar la votación y mostrar los resultados y la verificación | **Escrutinio** |

> En una elección real se debe quitar el recorrido del voto. Ver la sección
> *"Antes de usarlo en una elección real"* del README.

---

## 5. Ensayar con el sitio de prueba

1. Abrir el sitio de prueba (sección 3.2).
2. Ver el usuario y la contraseña del tribunal de prueba:
   ```bash
   cat datos/usuario_prueba.txt
   ```
3. Si no hay ninguna elección activa, crear una desde **Administración**, o con este
   comando, que crea una abierta por 12 horas con los 4 candidatos:
   ```bash
   VOTO_BASE=sistema_votacion_prueba .venv/bin/python -c "import cargar_datos; cargar_datos.crear_eleccion(); cargar_datos.registrar_votantes()"
   ```

**Cuidado con las pruebas automáticas.** `pruebas.py` crea y cierra sus propias
elecciones en la base de prueba. `pruebas_seguridad/probar_web.py` no corre si hay una
elección activa en el sitio de prueba: primero hay que finalizarla.

```bash
.venv/bin/python pruebas.py                                              # pruebas principales
.venv/bin/python -I pruebas_seguridad/probar_mysql.py .                  # pruebas de la base de datos
.venv/bin/python -I pruebas_seguridad/probar_web.py . /tmp/claves_web    # pruebas de la aplicación web
```

---

## 6. Ver lo que se guardó en la base de datos

### Como auditor (solo lectura; ve los datos cifrados)

```bash
mariadb -u auditor -p'Auditor2027!' sistema_votacion
```

Cambia `sistema_votacion` por `sistema_votacion_prueba` para ver la base de prueba.
Dentro de MariaDB:

```sql
SHOW FULL TABLES;
SELECT * FROM elecciones;
SELECT * FROM v_candidatos;
SELECT * FROM v_votantes;            -- DUI y correo se ven cifrados
SELECT * FROM votos\G                -- votos cifrados (las dos capas)
SELECT * FROM v_participacion;       -- registrados, votaron y votos en urna
SELECT * FROM v_resultados;          -- solo muestra elecciones finalizadas
SELECT * FROM auditoria ORDER BY id_auditoria DESC LIMIT 20;
SELECT * FROM v_auditoria_resumen;
exit
```

### Como administrador (ve DUI y correo descifrados)

La contraseña de `admin_votacion` está en `datos/bd_admin.ini`:

```bash
grep contrasena datos/bd_admin.ini
mariadb -u admin_votacion -p sistema_votacion
```

```sql
CALL sp_ver_votantes();              -- solo el rol administrador puede ejecutarlo
```

### Evidencias de usuarios, roles y privilegios (para la guía de Base de Datos)

```bash
sudo mariadb -e "SHOW GRANTS FOR 'admin_votacion'@'localhost';"
sudo mariadb -e "SHOW GRANTS FOR 'operador'@'localhost';"
sudo mariadb -e "SHOW GRANTS FOR 'auditor'@'localhost';"
sudo mariadb -e "SELECT User, Host, is_role, default_role FROM mysql.user WHERE User IN ('admin_votacion','operador','auditor','administrador');"
```

---

## 7. Datos de prueba

DUI inventados pero válidos (el sistema revisa el dígito verificador). `cargar_datos.py`
los registra como votantes:

```
52601815-7   90830166-1   13186091-3   39099603-2
08246281-4   94821993-5   51819093-7   78657975-9
78778932-3
```

`11111111-6` es un DUI válido que **no** está registrado: sirve para mostrar que un DUI no
registrado no puede votar.

---

## 8. Problemas comunes

| Mensaje o síntoma | Causa | Solución |
|---|---|---|
| `Can't connect to local MySQL server` o `Connection refused` | MariaDB está apagada | `sudo systemctl start mariadb` |
| `No existe .../datos/bd.ini` | No se hizo el paso 2.5, o se borró `datos/` | Repetir el bloque 3 del paso 2.5. Si se perdieron las contraseñas, ver la fila de "Access denied" |
| `Access denied for user 'operador'` | La contraseña de `datos/bd.ini` no es la de MySQL | Cambiarla: `sudo mariadb -e "ALTER USER 'operador'@'localhost' IDENTIFIED BY 'NUEVA';"` y poner la misma en `datos/bd.ini` |
| `Address already in use` al abrir la app | Ya hay otra copia de la app abierta en ese puerto | Cerrar la otra terminal, o ver quién lo usa: `ss -ltnp \| grep 800` |
| La página no abre | La app no está corriendo | Sección 3.2 |
| "La votación no está abierta" | La elección ya pasó su hora de cierre o todavía no empieza | Sección 4 |
| "Todavía no hay una elección" | No se ha creado ninguna | `cargar_datos.py` o **Administración → Nueva elección** |
| "Este DUI no está registrado como votante" | El DUI no está en la tabla votantes | **Administración → Registrar votante** |
| "Finalizar votación" no hace nada | Se canceló la ventana de confirmación del navegador | Volver a presionar y **aceptar** la ventana |
| "La clave del tribunal no es la misma con la que se cifró esta elección" | Se cambió o se perdió `datos/claves/privada.pem` | Recuperar el archivo original. Sin él, los votos de esa elección no se pueden abrir |
| Olvidé la contraseña del tribunal | | Ver abajo |

**Cambiar la contraseña de un usuario del tribunal** (pide el usuario y la contraseña
nueva, que no se ve):

```bash
.venv/bin/python -c "
import getpass, cripto, base_datos
usuario = input('Usuario: ')
sal, hash_nuevo = cripto.proteger_contrasena(getpass.getpass('Contraseña nueva: '))
conexion = base_datos.conectar()
filas = conexion.cursor().execute('UPDATE usuarios SET sal = %s, hash_contrasena = %s WHERE usuario = %s', (sal, hash_nuevo, usuario))
print('Contraseña cambiada.' if filas else 'Ese usuario no existe.')
"
```

Para el sitio de prueba, se pone `VOTO_BASE=sistema_votacion_prueba` al inicio del comando.

**Volver a cargar los procedimientos, vistas y triggers** después de cambiar
`esquema.sql`. No borra datos, ni claves, ni contraseñas:

```bash
sudo mariadb < esquema.sql
sed -e "s/sistema_votacion/sistema_votacion_prueba/g" -e "s/votacion_claves/votacion_claves_prueba/g" esquema.sql | sudo mariadb
```

---

## 9. Linux con MySQL 8 en lugar de MariaDB

- Instalar `mysql-server` en lugar de `mariadb-server`. El servicio se llama `mysqld`:
  `sudo systemctl enable --now mysqld`.
- En `esquema.sql`, en las tres líneas `SET DEFAULT ROLE` del final, cambiar `FOR` por
  `TO`. O agregar al `sed` de la sección 2.5:
  `-e "s/^SET DEFAULT ROLE \(.*\) FOR /SET DEFAULT ROLE \1 TO /"`.
- En los comandos de este documento, cambiar `mariadb` por `mysql`.

---

## 10. Mac (MySQL de Oracle)

En Mac se usa **MySQL Community Server de Oracle** en lugar de MariaDB. Todo lo demás
(Python, la aplicación y las pruebas) funciona igual. Solo cambian los comandos de la base
de datos.

### 10.1 Instalar

- **MySQL:** el instalador `.dmg` de MySQL Community Server, de dev.mysql.com. Durante la
  instalación se elige la contraseña de `root` de MySQL. MySQL queda en `/usr/local/mysql`.
- **Python 3 y git:** si no los tienes, el instalador de python.org y `xcode-select --install`.

MySQL se enciende y se apaga desde **Configuración del Sistema → MySQL**.

### 10.2 Crear las bases de datos

Lo mismo que la sección 2.5, con dos diferencias:
- en lugar de `sudo mariadb` se usa `/usr/local/mysql/bin/mysql -u root -p`, que pide la
  contraseña de `root` de MySQL;
- MySQL 8 escribe `SET DEFAULT ROLE ... TO` en lugar de `FOR`, así que el `sed` también
  cambia eso.

```bash
cd voto-seguro
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

CLAVE_ADMIN=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
CLAVE_OPERADOR=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")

sed -e "s/CAMBIAR_CONTRASENA_ADMIN/$CLAVE_ADMIN/" -e "s/CAMBIAR_CONTRASENA_OPERADOR/$CLAVE_OPERADOR/" \
    -e "s/^SET DEFAULT ROLE \(.*\) FOR /SET DEFAULT ROLE \1 TO /" \
    esquema.sql | /usr/local/mysql/bin/mysql -u root -p

sed -e "s/sistema_votacion/sistema_votacion_prueba/g" -e "s/votacion_claves/votacion_claves_prueba/g" \
    -e "s/^SET DEFAULT ROLE \(.*\) FOR /SET DEFAULT ROLE \1 TO /" \
    esquema.sql | /usr/local/mysql/bin/mysql -u root -p

mkdir -p datos
(umask 077
 printf '[mysql]\nhost = localhost\npuerto = 3306\nusuario = operador\ncontrasena = %s\nbase = sistema_votacion\n' "$CLAVE_OPERADOR" > datos/bd.ini
 printf '[mysql]\nhost = localhost\npuerto = 3306\nusuario = admin_votacion\ncontrasena = %s\nbase = sistema_votacion\n' "$CLAVE_ADMIN" > datos/bd_admin.ini)

.venv/bin/python cargar_datos.py
```

Para comprobarlo:

```bash
/usr/local/mysql/bin/mysql -u root -p sistema_votacion -e "SHOW FULL TABLES;"
```

### 10.3 Usarlo

- **Abrir la aplicación:** igual que en la sección 3.2 (`.venv/bin/python app.py`).
- **Ver la base de datos:** igual que en la sección 6, cambiando `mariadb` por
  `/usr/local/mysql/bin/mysql`. Los comandos que en Linux llevan `sudo mariadb` aquí son
  `/usr/local/mysql/bin/mysql -u root -p`.

> Si MySQL tiene **GTID** activado (`SELECT @@gtid_mode;` devuelve `ON`), la tabla
> `auditoria` tiene que ser InnoDB. `esquema.sql` ya la crea así.
