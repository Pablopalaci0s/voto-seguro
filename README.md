# Voto Seguro

Sistema básico de votación electrónica para el proyecto final de Criptografía y de
Gestión de Base de Datos. Los votos se cifran en dos capas:

1. **Aplicación:** RSA-OAEP + AES-GCM, con un sello HMAC. Solo se abre con la clave
   privada del tribunal, y hasta el escrutinio.
2. **Base de datos MySQL:** `AES_ENCRYPT`, con una clave guardada en una base aparte
   a la que la aplicación no tiene acceso.

En el escrutinio se cuenta con las dos capas, y los dos conteos tienen que coincidir.

Autores: Pablo Palacios, Salvador Ardón

## Cómo correrlo

> El proceso completo, paso a paso (instalar, arrancar cada día, preparar la elección de
> la presentación, ver la base de datos y resolver problemas), está en
> [INSTRUCCIONES.md](INSTRUCCIONES.md).

Necesitas Python 3.9 o más nuevo y MySQL 8 o MariaDB 10.10 o más nuevo.

### 1. Instalar la base de datos (una sola vez)

`esquema.sql` crea la base `sistema_votacion` con sus tablas, procedimientos, vistas,
triggers, usuarios y roles. Antes de correrlo hay que cambiar las contraseñas de
`admin_votacion` y `operador`. Estos comandos las generan al azar y las guardan en
`datos/` (esa carpeta no se sube al repositorio):

```bash
CLAVE_ADMIN=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
CLAVE_OPERADOR=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")

sed -e "s/CAMBIAR_CONTRASENA_ADMIN/$CLAVE_ADMIN/" -e "s/CAMBIAR_CONTRASENA_OPERADOR/$CLAVE_OPERADOR/" esquema.sql | sudo mariadb

# copia para las pruebas, así no quedan votos de prueba en la base real
sed -e "s/sistema_votacion/sistema_votacion_prueba/g" -e "s/votacion_claves/votacion_claves_prueba/g" esquema.sql | sudo mariadb

mkdir -p datos
(umask 077
 printf '[mysql]\nhost = localhost\npuerto = 3306\nusuario = operador\ncontrasena = %s\nbase = sistema_votacion\n' "$CLAVE_OPERADOR" > datos/bd.ini
 printf '[mysql]\nhost = localhost\npuerto = 3306\nusuario = admin_votacion\ncontrasena = %s\nbase = sistema_votacion\n' "$CLAVE_ADMIN" > datos/bd_admin.ini)
```

Si se usa MySQL 8 en lugar de MariaDB, hay que cambiar `FOR` por `TO` en las tres
líneas `SET DEFAULT ROLE` del final de `esquema.sql`.

### 2. Instalar Python y cargar los datos iniciales

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python cargar_datos.py
```

`cargar_datos.py` pide el usuario y la contraseña del primer miembro del tribunal
(rol administrador), crea una elección de demostración abierta por 12 horas con los
4 candidatos y registra como votantes los DUI de prueba.

### 3. Abrir la aplicación

```bash
python app.py
```

Después abre en el navegador: http://127.0.0.1:8000

Para apagarla, presiona `Ctrl + C` en la terminal.

Crear elecciones, registrar candidatos y votantes, y cerrar la votación piden el
usuario y la contraseña del tribunal (tabla `usuarios`, contraseñas con scrypt).

## Antes de usarlo en una elección real

Después de votar, la aplicación muestra el **recorrido del voto** que pide la guía de
Criptografía: el candidato, la clave AES, el voto cifrado, la urna y el voto descifrado
con la clave privada del tribunal. Sirve para explicar el cifrado en la presentación,
pero en una elección real hay que quitarlo: con una foto de esa pantalla el votante
podría demostrarle a otra persona por quién votó, y la clave privada solo se debería
usar en el escrutinio.

Todo lo que hay que borrar está entre dos marcas:

```
# ===== INICIO DEMOSTRACION: ... =====          (en los .py)
{# ===== INICIO DEMOSTRACION: ... ===== #}      (en los .html)
...
# ===== FIN DEMOSTRACION =====
```

Para encontrarlas:

```bash
grep -rn "DEMOSTRACION" --include=*.py --include=*.html . --exclude-dir=.venv
```

Hay que borrar desde cada `INICIO DEMOSTRACION` hasta su `FIN DEMOSTRACION`, con las dos
líneas de las marcas incluidas. Están en `app.py`, `urna.py`, `templates/recorrido.html`
y `pruebas_seguridad/probar_web.py`. Después de borrarlas, la confirmación de voto solo
muestra el código de papeleta y la hora, y todas las pruebas siguen pasando.

## Pruebas

```bash
python pruebas.py
```

Hace las 24 combinaciones de voto y clave (mínimo pedido: 18), las situaciones
obligatorias y los ataques de la revisión de seguridad. Usa la base
`sistema_votacion_prueba`, no la real.

En `pruebas_seguridad/` hay más pruebas: las de la base de datos (usuarios, roles,
cifrado, triggers), la de la aplicación web completa y los ataques contra las
versiones anteriores. Cada archivo explica al inicio cómo se corre.

## DUI de prueba

El sistema revisa el dígito verificador del DUI. Estos números son inventados pero
válidos, sirven para la demostración:

```
52601815-7   90830166-1   13186091-3   39099603-2
08246281-4   94821993-5   51819093-7   78657975-9
78778932-3
```

Para votar, el DUI tiene que estar registrado como votante (`cargar_datos.py` registra
estos nueve, o se agregan desde Administración).

## Archivos

| Archivo | Qué hace |
|---|---|
| `app.py` | El servidor web con Flask (páginas de Votar, Urna, Escrutinio y Admin) |
| `templates/` | Las páginas HTML. `recorrido.html` muestra el recorrido del voto después de votar |
| `static/estilos.css` | Los colores y el diseño |
| `static/logo.png` | Logo de ESINTEC |
| `cripto.py` | Generar claves, cifrar y descifrar votos, hash SHA-256, sellos HMAC y contraseñas con scrypt |
| `urna.py` | Une el cifrado con la base de datos: emitir votos, verificar la urna y hacer el escrutinio |
| `base_datos.py` | Conexión a MySQL con el usuario `operador` y llamadas a los procedimientos |
| `esquema.sql` | Script completo de la base de datos: tablas, restricciones, procedimientos, vistas, triggers, usuarios y roles |
| `cargar_datos.py` | Primer usuario del tribunal, elección de demostración y votantes de prueba |
| `pruebas.py` | Las pruebas principales del proyecto |
| `pruebas_seguridad/` | Pruebas de la base de datos, de la web y de los ataques |

La primera vez que se abre la app se crean en `datos/claves/` la clave privada RSA del
tribunal y la clave secreta de los sellos HMAC, las dos con permiso 600.
