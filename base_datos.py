# Acceso a la base de datos MySQL de Voto Seguro (sistema_votacion).
#
# La aplicacion se conecta con el usuario "operador", que solo puede leer,
# insertar, actualizar y ejecutar los procedimientos del proceso electoral.
# Todo lo importante (validar, cifrar DUI/correo/voto, evitar el doble voto)
# lo hacen los procedimientos almacenados de esquema.sql.
#
# Los datos de conexion se leen de datos/bd.ini, que no se sube al repositorio:
#
#   [mysql]
#   host = localhost
#   puerto = 3306
#   usuario = operador
#   contrasena = la que pusiste en esquema.sql
#   base = sistema_votacion
#
# En la nube (Render) no hay carpeta datos, asi que los mismos datos se
# leen de variables de entorno: VOTO_BD_HOST, VOTO_BD_PUERTO,
# VOTO_BD_USUARIO, VOTO_BD_CONTRASENA y VOTO_BD_NOMBRE. Si ademas esta
# VOTO_BD_CA (el certificado del servidor MySQL), la conexion va cifrada
# con TLS y se revisa que el servidor sea el correcto.

import os
import configparser

import pymysql
import pymysql.cursors

import cripto


CARPETA_DATOS = os.path.join(cripto.CARPETA_BASE, "datos")
RUTA_CONFIG = os.path.join(CARPETA_DATOS, "bd.ini")

# codigo de error de MySQL cuando un procedimiento o trigger hace SIGNAL
ERROR_SIGNAL = 1644

# el modo SQL que trae MySQL 8 por defecto (lo usa la conexion a la nube)
MODO_SQL = "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION"

# si se le pone un nombre, se usa esa base en lugar de la de bd.ini.
# Lo usan las pruebas para trabajar en sistema_votacion_prueba, y el
# sitio de prueba se abre con:  VOTO_BASE=sistema_votacion_prueba python app.py
NOMBRE_BASE = os.environ.get("VOTO_BASE") or None


# ---------- conexion ----------

def leer_config():
    # en la nube los datos vienen de variables de entorno
    if os.environ.get("VOTO_BD_HOST"):
        return {
            "host": os.environ["VOTO_BD_HOST"],
            "puerto": os.environ.get("VOTO_BD_PUERTO", "3306"),
            "usuario": os.environ.get("VOTO_BD_USUARIO", ""),
            "contrasena": os.environ.get("VOTO_BD_CONTRASENA", ""),
            "base": os.environ.get("VOTO_BD_NOMBRE", "sistema_votacion"),
        }
    config = configparser.ConfigParser()
    if not config.read(RUTA_CONFIG, encoding="utf-8"):
        raise RuntimeError("No existe " + RUTA_CONFIG + ". Revisa las instrucciones en base_datos.py.")
    return dict(config["mysql"])


def conectar():
    config = leer_config()
    extras = {}
    if os.environ.get("VOTO_BD_CA"):
        # TLS: sin esto la contraseña y los datos viajarian en claro por internet
        extras["ssl"] = {"ca": os.environ["VOTO_BD_CA"]}
    if os.environ.get("VOTO_BD_HOST"):
        # el servidor de la nube esta en hora UTC. Las fechas de la eleccion
        # se escriben en hora de El Salvador, asi que NOW() tiene que usar la misma.
        # Ademas Aiven usa el modo ANSI; se pone el modo normal de MySQL para
        # que las consultas funcionen igual que en la computadora
        extras["init_command"] = ("SET time_zone = '" + os.environ.get("VOTO_BD_ZONA", "-06:00") + "', "
                                  "sql_mode = '" + MODO_SQL + "'")
    return pymysql.connect(
        host=config.get("host", "localhost"),
        port=int(config.get("puerto", 3306)),
        user=config.get("usuario", "operador"),
        password=config.get("contrasena", ""),
        database=NOMBRE_BASE or config.get("base", "sistema_votacion"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
        **extras
    )


# Ejecuta un procedimiento almacenado.
# Devuelve: si salio bien, el mensaje de error (o None) y las filas que devolvio.
def llamar(procedimiento, parametros):
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.callproc(procedimiento, parametros)
            filas = cursor.fetchall()
        return True, None, filas
    except pymysql.err.MySQLError as error:
        # los mensajes de SIGNAL ya vienen escritos para el usuario
        if error.args[0] == ERROR_SIGNAL:
            return False, error.args[1], None
        raise
    finally:
        conexion.close()


# Hace un SELECT y devuelve todas las filas.
def consultar(sql, parametros=()):
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
            return list(cursor.fetchall())
    finally:
        conexion.close()


# ---------- elecciones ----------

def crear_eleccion(nombre, fecha_inicio, fecha_cierre, huella_clave):
    ok, mensaje, filas = llamar("sp_crear_eleccion", (nombre, fecha_inicio, fecha_cierre, huella_clave))
    if not ok:
        return False, mensaje, None
    return True, "Elección creada.", filas[0]["id_eleccion"]


def cerrar_eleccion(id_eleccion):
    ok, mensaje, _ = llamar("sp_cerrar_eleccion", (id_eleccion,))
    return ok, mensaje


def leer_eleccion(id_eleccion):
    filas = consultar(
        "SELECT id_eleccion, nombre, fecha_inicio, fecha_cierre, estado, huella_clave "
        "FROM elecciones WHERE id_eleccion = %s",
        (id_eleccion,),
    )
    if not filas:
        return None
    return filas[0]


def eleccion_actual():
    # primero la activa; si no hay ninguna activa, la mas reciente
    filas = consultar(
        "SELECT id_eleccion, nombre, fecha_inicio, fecha_cierre, estado, huella_clave "
        "FROM elecciones ORDER BY estado = 'Activo' DESC, id_eleccion DESC LIMIT 1"
    )
    if not filas:
        return None
    return filas[0]


# ---------- candidatos ----------

def registrar_candidato(id_eleccion, nombre, cargo, partido, fotografia=None):
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(
                "INSERT INTO candidatos (id_eleccion, nombre, cargo, partido, fotografia) "
                "VALUES (%s, %s, %s, %s, %s)",
                (id_eleccion, nombre, cargo, partido, fotografia),
            )
            return cursor.lastrowid
    finally:
        conexion.close()


def leer_candidatos(id_eleccion):
    return consultar(
        "SELECT id_candidato, nombre, cargo, partido, fotografia "
        "FROM candidatos WHERE id_eleccion = %s ORDER BY id_candidato",
        (id_eleccion,),
    )


# ---------- votantes ----------

def registrar_votante(dui, nombre, apellido, carrera, correo):
    ok, mensaje, _ = llamar("sp_registrar_votante", (dui, nombre, apellido, carrera, correo))
    if not ok:
        return False, mensaje
    return True, "Votante registrado."


# ---------- votos ----------

# Recibe el DUI, la eleccion, el candidato y la papeleta que ya cifro
# cripto.py (capa 1). El procedimiento valida todo y agrega la capa 2.
# Devuelve: si salio bien y el mensaje.
def emitir_voto(dui, id_eleccion, id_candidato, entrada):
    ok, mensaje, _ = llamar("sp_emitir_voto", (
        dui, id_eleccion, id_candidato,
        entrada["papeleta"], entrada["nonce"], entrada["voto_cifrado"],
        entrada["clave_envuelta"], entrada["hash"], entrada["firma"],
    ))
    if not ok:
        return False, mensaje
    return True, "Tu voto fue emitido y guardado cifrado en la urna."


def leer_urna(id_eleccion):
    # solo la capa 1; la capa 2 (voto_bd) no la necesita la aplicacion
    return consultar(
        "SELECT id_voto AS papeleta, nonce, voto_cifrado, clave_envuelta, hash, firma "
        "FROM votos WHERE id_eleccion = %s ORDER BY id_voto",
        (id_eleccion,),
    )


# ---------- reportes (vistas) ----------

def participacion(id_eleccion):
    filas = consultar("SELECT * FROM v_participacion WHERE id_eleccion = %s", (id_eleccion,))
    if not filas:
        return None
    return filas[0]


def resultados(id_eleccion):
    # la vista solo devuelve filas si la eleccion ya esta finalizada
    return consultar(
        "SELECT id_candidato, candidato, votos, porcentaje, posicion "
        "FROM v_resultados WHERE id_eleccion = %s ORDER BY posicion, candidato",
        (id_eleccion,),
    )


# ---------- auditoria ----------

# Para lo que se rechaza en la aplicacion antes de llegar a MySQL,
# por ejemplo una contraseña del tribunal equivocada
def auditar(accion, tabla, detalle):
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(
                "INSERT INTO auditoria (usuario, accion, tabla, detalle) VALUES (USER(), %s, %s, %s)",
                (accion, tabla, detalle[:255]),
            )
    finally:
        conexion.close()


# ---------- usuarios del sistema ----------

def registrar_usuario(usuario, nombre_completo, rol, sal, hash_contrasena):
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(
                "INSERT INTO usuarios (usuario, nombre_completo, rol, sal, hash_contrasena) "
                "VALUES (%s, %s, %s, %s, %s)",
                (usuario, nombre_completo, rol, sal, hash_contrasena),
            )
    finally:
        conexion.close()


def leer_usuario(usuario):
    filas = consultar(
        "SELECT id_usuario, usuario, nombre_completo, rol, sal, hash_contrasena, activo "
        "FROM usuarios WHERE usuario = %s",
        (usuario,),
    )
    if not filas:
        return None
    return filas[0]
