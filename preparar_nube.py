# Prepara lo necesario para publicar Voto Seguro en la nube (Render + Aiven).
# Se corre en tu computadora, no en el servidor:
#   python preparar_nube.py
#
# Crea la carpeta datos_nube/ (no se sube a GitHub) con:
#   claves/privada.pem, claves/publica.pem y claves/secreto.key
#       las claves del tribunal SOLO para la nube. Son distintas a las de
#       tu computadora. Se suben a Render como Secret Files.
#   contrasenas.ini
#       las contraseñas nuevas de los usuarios de MySQL en la nube.
#   instalar_nube.sql
#       esquema.sql listo para correrlo en el MySQL de Aiven.
#
# Si la carpeta ya existe, NO cambia las claves ni las contraseñas:
# si cambiaran, los votos que ya estan en la nube no se podrian abrir.
# Los pasos completos estan en NUBE.md

import os
import re
import secrets
import configparser

import cripto


CARPETA = os.path.join(cripto.CARPETA_BASE, "datos_nube")
CARPETA_CLAVES = os.path.join(CARPETA, "claves")
RUTA_CONTRASENAS = os.path.join(CARPETA, "contrasenas.ini")
RUTA_SQL = os.path.join(CARPETA, "instalar_nube.sql")

# el modo SQL que trae MySQL 8 por defecto (el mismo de base_datos.py)
MODO_SQL = "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION"


def preparar_claves():
    privada = os.path.join(CARPETA_CLAVES, "privada.pem")
    if os.path.exists(privada):
        print("   Las claves de la nube ya existían, no se cambiaron.")
        return
    # uso las mismas funciones de cripto.py, pero guardando en datos_nube
    cripto.CARPETA_CLAVES = CARPETA_CLAVES
    cripto.RUTA_PRIVADA = privada
    cripto.RUTA_PUBLICA = os.path.join(CARPETA_CLAVES, "publica.pem")
    privada_rsa, publica_rsa = cripto.generar_claves()
    cripto.guardar_claves(privada_rsa, publica_rsa)
    # el secreto HMAC va en hexadecimal (64 letras y numeros) porque en
    # Render los Secret Files se pegan como texto. Sigue siendo de 256 bits.
    ruta_secreto = os.path.join(CARPETA_CLAVES, "secreto.key")
    with open(ruta_secreto, "w") as f:
        f.write(secrets.token_hex(32))
    os.chmod(ruta_secreto, 0o600)
    print("   Claves nuevas creadas en datos_nube/claves")


def preparar_contrasenas():
    config = configparser.ConfigParser()
    if os.path.exists(RUTA_CONTRASENAS):
        config.read(RUTA_CONTRASENAS, encoding="utf-8")
        print("   Las contraseñas ya existían, no se cambiaron.")
    else:
        config["mysql"] = {
            "admin_votacion": secrets.token_urlsafe(24),
            "app_operador": secrets.token_urlsafe(24),
            "app_auditor": secrets.token_urlsafe(24),
        }
        with open(RUTA_CONTRASENAS, "w", encoding="utf-8") as f:
            config.write(f)
        os.chmod(RUTA_CONTRASENAS, 0o600)
        print("   Contraseñas nuevas creadas en datos_nube/contrasenas.ini")
    return config["mysql"]


def preparar_sql(contrasenas):
    with open(os.path.join(cripto.CARPETA_BASE, "esquema.sql"), encoding="utf-8") as f:
        sql = f.read()

    sql = sql.replace("CAMBIAR_CONTRASENA_ADMIN", contrasenas["admin_votacion"])
    sql = sql.replace("CAMBIAR_CONTRASENA_OPERADOR", contrasenas["app_operador"])
    sql = sql.replace("Auditor2027!", contrasenas["app_auditor"])

    # En la nube la app no se conecta desde "localhost" sino desde Render,
    # asi que los usuarios van con '%' (desde cualquier lugar; igual piden
    # contraseña y TLS). Los roles ya se llaman operador@'%' y auditor@'%',
    # por eso los usuarios llevan otro nombre para no chocar con ellos.
    sql = sql.replace("'admin_votacion'@'localhost'", "'admin_votacion'@'%'")
    sql = sql.replace("'operador'@'localhost'", "'app_operador'@'%'")
    sql = sql.replace("'auditor'@'localhost'", "'app_auditor'@'%'")

    # Aiven usa MySQL 8, que escribe SET DEFAULT ROLE ... TO
    sql = re.sub(r"(?m)^SET DEFAULT ROLE (\S+) FOR ", r"SET DEFAULT ROLE \1 TO ", sql)
    # FLUSH PRIVILEGES no hace falta despues de CREATE USER y GRANT, y en Aiven
    # el usuario administrador no tiene permiso para correrlo
    sql = re.sub(r"(?m)^FLUSH PRIVILEGES;", "-- FLUSH PRIVILEGES; (no hace falta en la nube)", sql)

    # Aiven trabaja en modo ANSI (ahi || une textos y las comillas dobles son
    # nombres). Los procedimientos, triggers y vistas guardan el modo con el que
    # se crearon, asi que se instalan con el mismo modo que trae MySQL normal.
    sql = "SET SESSION sql_mode = '" + MODO_SQL + "';\n\n" + sql

    with open(RUTA_SQL, "w", encoding="utf-8") as f:
        f.write(sql)
    os.chmod(RUTA_SQL, 0o600)
    print("   Script de instalación creado: datos_nube/instalar_nube.sql")


if __name__ == "__main__":
    os.makedirs(CARPETA_CLAVES, exist_ok=True)
    os.chmod(CARPETA, 0o700)
    os.chmod(CARPETA_CLAVES, 0o700)
    print("Preparando datos_nube/ ...")
    preparar_claves()
    contrasenas = preparar_contrasenas()
    preparar_sql(contrasenas)
    print()
    print("Listo. Sigue con el paso 3 de NUBE.md.")
    print("No subas la carpeta datos_nube a GitHub ni la mandes por WhatsApp.")
