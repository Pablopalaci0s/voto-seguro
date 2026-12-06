# Publicar Voto Seguro en internet (Render + Aiven, gratis)

- **Render** corre la página (Flask con gunicorn).
- **Aiven** tiene la base de datos MySQL. Render no da MySQL gratis.

La página queda en una dirección como `https://voto-seguro.onrender.com`.
Como es el plan gratis, si nadie la usa por un rato se "duerme" y la
primera visita tarda casi un minuto en cargar.

Los comandos son para Mac (en Windows cambia la forma de poner las
variables de entorno). Todo se hace desde la carpeta del proyecto.


## 1. Crear la base de datos en Aiven

1. Crear una cuenta en https://aiven.io (plan gratis).
2. Crear un servicio **MySQL** con el plan **Free**.
3. Cuando esté en "Running", copiar de la página del servicio:
   **Host**, **Port**, **User** (avnadmin) y **Password**.
4. Descargar el **CA certificate** y guardarlo como `datos_nube/ca.pem`.


## 2. Preparar claves y contraseñas

```
python preparar_nube.py
```

Crea la carpeta `datos_nube/` con las claves del tribunal para la nube,
las contraseñas de los usuarios de MySQL y el script `instalar_nube.sql`.
Esa carpeta **no se sube a GitHub** y no se manda por WhatsApp.
Si se corre otra vez, no cambia nada de lo que ya existe.


## 3. Instalar la base en Aiven

Pide la contraseña de avnadmin (la del paso 1):

```
mysql -h HOST -P PUERTO -u avnadmin -p --ssl-ca=datos_nube/ca.pem --ssl-mode=VERIFY_IDENTITY --default-character-set=utf8mb4 < datos_nube/instalar_nube.sql
```

Aiven trabaja en modo ANSI (ahí `||` une textos y las comillas dobles
son nombres). Por eso `instalar_nube.sql` empieza poniendo el modo normal
de MySQL, y la app hace lo mismo al conectarse.

Esto crea las bases `sistema_votacion` y `votacion_claves`, con las
tablas, procedimientos, vistas, triggers, roles y estos usuarios:

| Usuario        | Rol           | Para qué                         |
|----------------|---------------|----------------------------------|
| admin_votacion | administrador | Administrar la base              |
| app_operador   | operador      | El que usa la página web         |
| app_auditor    | auditor       | Solo lectura                     |

En la nube los usuarios se llaman `app_operador` y `app_auditor` porque
los roles ya se llaman `operador` y `auditor`, y en la nube los usuarios
no pueden ir con `localhost`.


## 4. Cargar el usuario del tribunal y la elección

Se corre desde tu computadora, pero apuntando a Aiven. La contraseña de
`app_operador` se lee de `datos_nube/contrasenas.ini`, así no hay que
escribirla:

```
VOTO_BD_CONTRASENA="$(python -c "import configparser; c = configparser.ConfigParser(); c.read('datos_nube/contrasenas.ini'); print(c['mysql']['app_operador'])")" VOTO_BD_HOST=HOST VOTO_BD_PUERTO=PUERTO VOTO_BD_USUARIO=app_operador VOTO_BD_CA=datos_nube/ca.pem VOTO_CLAVES=datos_nube/claves python cargar_datos.py
```

Pide el usuario y la contraseña del tribunal (mínimo 12 caracteres).


## 5. Crear la página en Render

1. Crear una cuenta en https://render.com entrando con GitHub.
2. **New > Blueprint** y elegir el repositorio `voto-seguro`.
   Render lee `render.yaml` y crea el servicio `voto-seguro`.
3. Llenar las variables que pide:
   - `VOTO_BD_HOST` y `VOTO_BD_PUERTO`: los de Aiven.
   - `VOTO_BD_CONTRASENA`: la de `app_operador` en `datos_nube/contrasenas.ini`.
4. En el servicio, **Environment > Secret Files**, agregar 4 archivos
   copiando el contenido de cada uno:

   | Nombre en Render | Archivo en tu computadora     |
   |------------------|-------------------------------|
   | privada.pem      | datos_nube/claves/privada.pem |
   | publica.pem      | datos_nube/claves/publica.pem |
   | secreto.key      | datos_nube/claves/secreto.key |
   | ca.pem           | datos_nube/ca.pem             |

5. Guardar y esperar a que el despliegue diga **Live**.


## Por qué las claves van como Secret Files

En Render el disco se borra cada vez que el servidor se reinicia. Si las
claves se crearan ahí, al reiniciar se crearían otras y los votos
guardados ya no se podrían abrir. Por eso:

- Las claves se crean una sola vez en tu computadora (paso 2).
- Render las lee de `/etc/secrets` (variable `VOTO_CLAVES`).
- Si faltan, la app da error en lugar de crear claves nuevas.

La conexión a Aiven va cifrada con TLS (variable `VOTO_BD_CA`), y la base
usa la hora de El Salvador para abrir y cerrar la elección a tiempo.


## Antes de compartir el enlace

- Es una demostración: el recorrido del voto descifra el voto apenas se
  emite (bloques DEMOSTRACION). Para una elección real se quitan.
- Solo pueden votar los DUI registrados por `cargar_datos.py`.
- Si algo sale mal, la versión anterior está en la etiqueta de Git
  `respaldo-antes-de-render`.
