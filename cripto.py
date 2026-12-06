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
import hmac
import base64
import hashlib

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


# las rutas parten de la carpeta del proyecto, asi funciona desde donde sea
CARPETA_BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA_CLAVES = os.path.join(CARPETA_BASE, "datos", "claves")

# En la nube (Render) el disco se borra cada vez que se reinicia el servidor.
# Ahi las claves se suben aparte como "Secret Files" y VOTO_CLAVES dice en
# que carpeta quedan (en Render es /etc/secrets). En ese caso la app nunca
# crea claves nuevas: si faltan, mejor que falle a que cambie las claves y
# ya no se puedan abrir los votos guardados.
CLAVES_FIJAS = bool(os.environ.get("VOTO_CLAVES"))
if CLAVES_FIJAS:
    CARPETA_CLAVES = os.environ["VOTO_CLAVES"]
RUTA_PRIVADA = os.path.join(CARPETA_CLAVES, "privada.pem")
RUTA_PUBLICA = os.path.join(CARPETA_CLAVES, "publica.pem")
RUTA_SECRETO = os.path.join(CARPETA_CLAVES, "secreto.key")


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


# ---------- clave secreta del servidor para los sellos HMAC ----------

# El SHA-256 solo no alcanza: cualquiera lo puede calcular. Por ejemplo,
# solo hay 100 millones de DUI posibles y se pueden probar todos en
# un par de minutos. Con HMAC se mezcla el texto con una clave secreta,
# y sin esa clave no se puede calcular ni falsificar el resultado.

def generar_secreto():
    os.makedirs(CARPETA_CLAVES, exist_ok=True)
    with open(RUTA_SECRETO, "wb") as f:
        f.write(os.urandom(32))
    # 600 = solo el dueño del archivo lo puede leer
    os.chmod(RUTA_SECRETO, 0o600)


def cargar_secreto():
    if not os.path.exists(RUTA_SECRETO):
        if CLAVES_FIJAS:
            raise RuntimeError("Falta " + RUTA_SECRETO + ". En la nube hay que subirlo como Secret File.")
        generar_secreto()
    with open(RUTA_SECRETO, "rb") as f:
        return f.read()


def calcular_sello(texto):
    secreto = cargar_secreto()
    return hmac.new(secreto, texto.encode("utf-8"), hashlib.sha256).hexdigest()


# ---------- contraseñas del personal del tribunal ----------

# Las contraseñas no se guardan, solo su resultado con scrypt.
# scrypt es lento a proposito y usa mucha memoria: probar millones de
# contraseñas para adivinar una se vuelve muy caro. La sal es distinta
# para cada usuario, asi dos contraseñas iguales no dan el mismo resultado.

def proteger_contrasena(contrasena, sal_hex=None):
    if sal_hex is None:
        sal_hex = os.urandom(16).hex()
    # uso el scrypt de la libreria cryptography porque el de hashlib no
    # existe en el Python que trae la Mac (le falta OpenSSL)
    kdf = Scrypt(salt=bytes.fromhex(sal_hex), length=64, n=2 ** 14, r=8, p=1)
    resultado = kdf.derive(contrasena.encode("utf-8"))
    return sal_hex, resultado.hex()


def contrasena_correcta(contrasena, sal_hex, hash_guardado):
    _, calculado = proteger_contrasena(contrasena, sal_hex)
    # compare_digest compara sin dar pistas por el tiempo que tarda
    return hmac.compare_digest(calculado, hash_guardado)


# ---------- claves RSA de la junta electoral ----------

def generar_claves(tamano=2048):
    # 2048 bits es el minimo que se recomienda hoy para RSA
    privada = rsa.generate_private_key(public_exponent=65537, key_size=tamano)
    publica = privada.public_key()
    return privada, publica


def guardar_claves(privada, publica):
    os.makedirs(CARPETA_CLAVES, exist_ok=True)

    # la privada la guardo sin contraseña para que sea facil la demo,
    # pero con permiso 600 para que otros usuarios del equipo no la lean.
    # En un sistema real tendria que ir con contraseña y en otro equipo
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
    os.chmod(RUTA_PRIVADA, 0o600)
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

# Recibe el nombre del candidato y devuelve el voto cifrado.
# Tambien devuelve los pasos intermedios para mostrarlos en el
# "recorrido del voto".
def cifrar_voto(voto, clave_publica):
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
