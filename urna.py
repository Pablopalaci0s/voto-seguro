# La urna electronica y el control de votantes.
#
# Todo se guarda en archivos JSON dentro de la carpeta "datos":
#   - votantes.json -> solo la huella SHA-256 de los carnets que ya votaron
#   - urna.json     -> los votos cifrados, sin ningun dato del votante
#   - eleccion.json -> si la votacion sigue abierta o ya se cerro
#
# Los dos primeros archivos van separados a proposito, asi no hay forma
# de saber que voto le pertenece a cada persona.

import os
import json
import uuid
import random
from datetime import datetime

import cripto


CANDIDATOS = ["Ana Martínez", "Carlos Rivera", "Lucía Hernández"]

CARPETA_DATOS = os.path.join(cripto.CARPETA_BASE, "datos")
RUTA_VOTANTES = os.path.join(CARPETA_DATOS, "votantes.json")
RUTA_URNA = os.path.join(CARPETA_DATOS, "urna.json")
RUTA_ELECCION = os.path.join(CARPETA_DATOS, "eleccion.json")


# ---------- lectura y escritura de los JSON ----------

def leer_json(ruta, por_defecto):
    if not os.path.exists(ruta):
        return por_defecto
    with open(ruta, "r", encoding="utf-8") as f:
        return json.load(f)


def escribir_json(ruta, datos):
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)


# ---------- estado de la eleccion ----------

def estado_eleccion():
    return leer_json(RUTA_ELECCION, {"abierta": True, "inicio": None, "cierre": None})


def iniciar_eleccion():
    # borra todo y deja la eleccion lista para empezar de cero
    escribir_json(RUTA_VOTANTES, [])
    escribir_json(RUTA_URNA, [])
    escribir_json(RUTA_ELECCION, {
        "abierta": True,
        "inicio": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cierre": None,
    })


def cerrar_eleccion():
    estado = estado_eleccion()
    estado["abierta"] = False
    estado["cierre"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    escribir_json(RUTA_ELECCION, estado)


# ---------- control de votantes ----------

def limpiar_carnet(carnet):
    # quito espacios y guiones para que "12345-6" y "123456" cuenten igual
    return carnet.strip().upper().replace("-", "").replace(" ", "")


def ya_voto(carnet):
    huella = cripto.calcular_hash(limpiar_carnet(carnet))
    return huella in leer_json(RUTA_VOTANTES, [])


def marcar_como_votante(carnet):
    # no guardo el carnet tal cual, solo su hash
    votantes = leer_json(RUTA_VOTANTES, [])
    votantes.append(cripto.calcular_hash(limpiar_carnet(carnet)))
    escribir_json(RUTA_VOTANTES, votantes)


def total_votantes():
    return len(leer_json(RUTA_VOTANTES, []))


# ---------- la urna ----------

def leer_urna():
    return leer_json(RUTA_URNA, [])


def total_votos():
    return len(leer_urna())


def hash_de_entrada(entrada):
    # la huella se saca de las tres partes cifradas juntas
    contenido = entrada["nonce"] + entrada["voto_cifrado"] + entrada["clave_envuelta"]
    return cripto.calcular_hash(contenido)


def guardar_en_urna(paquete):
    urna = leer_urna()
    entrada = {
        # un codigo al azar para identificar la papeleta, no tiene nada del votante
        "papeleta": uuid.uuid4().hex[:8].upper(),
        "nonce": paquete["nonce"],
        "voto_cifrado": paquete["voto_cifrado"],
        "clave_envuelta": paquete["clave_envuelta"],
    }
    entrada["hash"] = hash_de_entrada(entrada)
    urna.append(entrada)
    escribir_json(RUTA_URNA, urna)
    return entrada


def emitir_voto(carnet, candidato, clave_publica):
    """Hace todo el proceso de votar y devuelve (ok, mensaje, pasos, entrada)."""
    if not estado_eleccion()["abierta"]:
        return False, "La votación ya fue cerrada.", None, None

    if limpiar_carnet(carnet) == "":
        return False, "Escribe tu número de carnet.", None, None

    if candidato not in CANDIDATOS:
        return False, "Ese candidato no existe.", None, None

    if ya_voto(carnet):
        return False, "Este carnet ya votó. No se puede votar dos veces.", None, None

    paquete, pasos = cripto.cifrar_voto(candidato, clave_publica)
    entrada = guardar_en_urna(paquete)

    # se marca hasta el final, por si algo fallo antes no se pierde el derecho a votar
    marcar_como_votante(carnet)
    return True, "Tu voto fue emitido y guardado cifrado en la urna.", pasos, entrada


def verificar_integridad():
    # revisa que ninguna papeleta haya sido cambiada desde que se guardo
    malas = []
    for entrada in leer_urna():
        if hash_de_entrada(entrada) != entrada["hash"]:
            malas.append(entrada["papeleta"])
    return malas


# ---------- escrutinio ----------

def escrutinio(clave_privada):
    urna = leer_urna()

    # revuelvo las papeletas antes de abrirlas, asi el orden en que se
    # votó no da pistas de quien voto por quien
    papeletas = urna[:]
    random.shuffle(papeletas)

    conteo = {c: 0 for c in CANDIDATOS}
    detalle = []
    errores = []

    for entrada in papeletas:
        if hash_de_entrada(entrada) != entrada["hash"]:
            errores.append(entrada["papeleta"] + ": la huella no coincide")
            continue
        try:
            voto = cripto.descifrar_voto(entrada, clave_privada)
        except Exception:
            errores.append(entrada["papeleta"] + ": no se pudo descifrar")
            continue

        if voto in conteo:
            conteo[voto] += 1
        else:
            errores.append(entrada["papeleta"] + ": candidato desconocido")

        detalle.append({
            "papeleta": entrada["papeleta"],
            "voto_cifrado": entrada["voto_cifrado"][:24] + "...",
            "voto_descifrado": voto,
        })

    return {
        "conteo": conteo,
        "detalle": detalle,
        "errores": errores,
        "registrados": len(urna),
        "contados": sum(conteo.values()),
        "votantes": total_votantes(),
    }
