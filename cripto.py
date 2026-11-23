# Aqui va toda la parte de criptografia del proyecto.
# Uso cifrado hibrido: RSA-OAEP + AES-GCM (lo que vimos en el bloque 6).
#
# La idea en corto:
#   1. La junta electoral tiene un par de claves RSA (publica y privada).
#   2. Cada voto se cifra con AES-GCM usando una clave nueva y al azar.
#   3. Esa clave AES se "encierra" con la clave publica RSA de la junta.
#   4. Solo quien tenga la clave privada RSA puede sacar la clave AES
#      y con ella leer el voto. Eso pasa hasta el escrutinio.

import os
import base64
import hashlib

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes, serialization


# las rutas parten de la carpeta del proyecto, asi funciona desde donde sea
CARPETA_BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA_CLAVES = os.path.join(CARPETA_BASE, "datos", "claves")
RUTA_PRIVADA = os.path.join(CARPETA_CLAVES, "privada.pem")
RUTA_PUBLICA = os.path.join(CARPETA_CLAVES, "publica.pem")


# ---------- pequeñas ayudas para mostrar bytes ----------

def a_base64(datos):
    # los bytes no se pueden guardar en JSON, asi que los paso a texto
    return base64.b64encode(datos).decode("utf-8")


def desde_base64(texto):
    return base64.b64decode(texto)


def calcular_hash(texto):
    # SHA-256 nos da una "huella" de 64 caracteres.
    # Si alguien cambia aunque sea una letra, la huella cambia por completo.
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


# ---------- claves RSA de la junta electoral ----------

def generar_claves(tamano=2048):
    # 2048 bits es el minimo que se recomienda hoy para RSA
    privada = rsa.generate_private_key(public_exponent=65537, key_size=tamano)
    publica = privada.public_key()
    return privada, publica


def guardar_claves(privada, publica):
    os.makedirs(CARPETA_CLAVES, exist_ok=True)

    # la privada la guardo sin contraseña para que sea facil la demo,
    # en un sistema real esto tendria que ir protegido
    pem_privada = privada.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pem_publica = publica.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    with open(RUTA_PRIVADA, "wb") as f:
        f.write(pem_privada)
    with open(RUTA_PUBLICA, "wb") as f:
        f.write(pem_publica)


def cargar_claves():
    # si todavia no hay claves, devuelvo None y la app avisa
    if not os.path.exists(RUTA_PRIVADA) or not os.path.exists(RUTA_PUBLICA):
        return None, None

    with open(RUTA_PRIVADA, "rb") as f:
        privada = serialization.load_pem_private_key(f.read(), password=None)
    with open(RUTA_PUBLICA, "rb") as f:
        publica = serialization.load_pem_public_key(f.read())
    return privada, publica


def huella_clave_publica(publica):
    # sirve para identificar con que clave se cifro sin mostrar la clave entera
    pem = publica.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(pem).hexdigest()[:16]


# OAEP es el relleno que se usa con RSA para cifrar.
# Lo pongo en una funcion porque se usa igual al cifrar y al descifrar.
def relleno_oaep():
    return padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )


# ---------- cifrar y descifrar un voto ----------

def cifrar_voto(voto, clave_publica):
    """Recibe el nombre del candidato y devuelve el voto cifrado.

    Tambien devuelve los pasos intermedios para poder mostrarlos en
    la pantalla de "recorrido del voto".
    """
    texto_bytes = voto.encode("utf-8")

    # paso 1: clave AES de 256 bits, una distinta para cada voto
    clave_aes = AESGCM.generate_key(bit_length=256)

    # paso 2: el nonce es un numero de 12 bytes que no se debe repetir
    nonce = os.urandom(12)

    # paso 3: ciframos el voto. GCM ademas agrega una etiqueta de 16 bytes
    # al final que detecta si alguien modifico el cifrado
    aes = AESGCM(clave_aes)
    cifrado = aes.encrypt(nonce, texto_bytes, None)

    # paso 4: la clave AES se cifra con la clave publica RSA de la junta
    clave_envuelta = clave_publica.encrypt(clave_aes, relleno_oaep())

    paquete = {
        "nonce": a_base64(nonce),
        "voto_cifrado": a_base64(cifrado),
        "clave_envuelta": a_base64(clave_envuelta),
    }

    # esto solo es para la visualizacion, NO se guarda en la urna
    pasos = {
        "voto_original": voto,
        "voto_en_bytes": texto_bytes.hex(" "),
        "clave_aes": clave_aes.hex(),
        "nonce": nonce.hex(),
        "voto_cifrado_hex": cifrado.hex(),
        "clave_envuelta": paquete["clave_envuelta"],
    }
    return paquete, pasos


def descifrar_voto(paquete, clave_privada):
    # primero recuperamos la clave AES usando la privada RSA
    clave_envuelta = desde_base64(paquete["clave_envuelta"])
    clave_aes = clave_privada.decrypt(clave_envuelta, relleno_oaep())

    # con la clave AES y el mismo nonce desciframos el voto
    nonce = desde_base64(paquete["nonce"])
    cifrado = desde_base64(paquete["voto_cifrado"])
    aes = AESGCM(clave_aes)

    # si el cifrado fue alterado, esta linea lanza un error (InvalidTag)
    texto_bytes = aes.decrypt(nonce, cifrado, None)
    return texto_bytes.decode("utf-8")
