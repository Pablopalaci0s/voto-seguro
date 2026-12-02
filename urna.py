# La urna electronica y el control de votantes.
#
# Todo se guarda en archivos JSON dentro de la carpeta "datos":
#   - votantes.json -> solo el sello HMAC de los DUI que ya votaron, ordenados
#   - urna.json     -> los votos cifrados, sin ningun dato del votante y en
#                      un orden al azar
#   - eleccion.json -> si la votacion sigue abierta o ya se cerro
#
# Los dos primeros archivos van separados a proposito, y ninguno guarda el
# orden en que llego la gente. Si se guardaran en el mismo orden, el votante
# numero 3 de una lista seria la papeleta numero 3 de la otra.

import os
import json
import secrets
import threading
from datetime import datetime

import cripto


CANDIDATOS = ["Pablo Palacios", "Salvador Ardón", "Walter Flores", "Derian Reyes"]

CARPETA_DATOS = os.path.join(cripto.CARPETA_BASE, "datos")
RUTA_VOTANTES = os.path.join(CARPETA_DATOS, "votantes.json")
RUTA_URNA = os.path.join(CARPETA_DATOS, "urna.json")
RUTA_ELECCION = os.path.join(CARPETA_DATOS, "eleccion.json")

# Flask puede atender a varias personas al mismo tiempo. Si dos peticiones
# con el mismo DUI llegan juntas, las dos podrian pasar el "ya voto?" antes
# de que alguna lo marque. El candado deja pasar a una sola a la vez.
candado = threading.Lock()


# ---------- lectura y escritura de los JSON ----------

def leer_json(ruta, por_defecto):
    if not os.path.exists(ruta):
        return por_defecto
    with open(ruta, "r", encoding="utf-8") as f:
        return json.load(f)


def escribir_json(ruta, datos):
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    # primero escribo en un archivo temporal y luego lo cambio por el real.
    # Asi nadie llega a leer un JSON escrito a medias
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)
    os.replace(temporal, ruta)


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

def limpiar_dui(dui):
    # dejo solo los numeros, asi "01234567-8" y "012345678" cuentan igual
    numeros = ""
    for caracter in dui:
        if caracter.isdigit():
            numeros += caracter
    return numeros


# Revisa que el DUI tenga 9 numeros y que el digito verificador cuadre.
# El DUI salvadoreño es 00000000-0. El ultimo numero se calcula asi:
# cada uno de los primeros 8 digitos se multiplica por 9, 8, 7, ..., 2,
# se suman los resultados y el verificador es 10 menos el residuo de
# dividir esa suma entre 10 (si da 10, el verificador es 0).
def dui_valido(dui):
    numeros = limpiar_dui(dui)
    if len(numeros) != 9:
        return False

    suma = 0
    peso = 9
    for digito in numeros[:8]:
        suma += int(digito) * peso
        peso -= 1

    verificador = 10 - (suma % 10)
    if verificador == 10:
        verificador = 0

    return verificador == int(numeros[8])


def ya_voto(dui):
    sello = cripto.calcular_sello(limpiar_dui(dui))
    return sello in leer_json(RUTA_VOTANTES, [])


def marcar_como_votante(dui):
    # no guardo el DUI tal cual, solo su sello HMAC
    votantes = leer_json(RUTA_VOTANTES, [])
    votantes.append(cripto.calcular_sello(limpiar_dui(dui)))
    # los ordeno para que la lista no diga quien voto primero
    votantes.sort()
    escribir_json(RUTA_VOTANTES, votantes)


def total_votantes():
    return len(leer_json(RUTA_VOTANTES, []))


# ---------- la urna ----------

def leer_urna():
    return leer_json(RUTA_URNA, [])


def total_votos():
    return len(leer_urna())


def sello_de_entrada(entrada):
    # el sello se saca de las partes de la papeleta con HMAC. Con un hash
    # normal alguien podria meter una papeleta falsa y calcularle su hash,
    # pero sin la clave secreta del servidor no puede hacer un sello valido
    contenido = entrada["papeleta"] + entrada["nonce"] + entrada["voto_cifrado"] + entrada["clave_envuelta"]
    return cripto.calcular_sello(contenido)


def codigo_nuevo(urna):
    # 12 caracteres al azar, y reviso que no se repita con otra papeleta
    usados = []
    for entrada in urna:
        usados.append(entrada["papeleta"])
    codigo = secrets.token_hex(6).upper()
    while codigo in usados:
        codigo = secrets.token_hex(6).upper()
    return codigo


def guardar_en_urna(paquete):
    urna = leer_urna()
    entrada = {
        # un codigo al azar para identificar la papeleta, no tiene nada del votante
        "papeleta": codigo_nuevo(urna),
        "nonce": paquete["nonce"],
        "voto_cifrado": paquete["voto_cifrado"],
        "clave_envuelta": paquete["clave_envuelta"],
    }
    entrada["sello"] = sello_de_entrada(entrada)

    # la meto en una posicion al azar y no al final, asi el orden de la urna
    # no dice en que orden llego cada persona
    posicion = secrets.randbelow(len(urna) + 1)
    urna.insert(posicion, entrada)
    escribir_json(RUTA_URNA, urna)
    return entrada


# Hace todo el proceso de votar.
# Devuelve: si salio bien, el mensaje, los pasos del cifrado y la papeleta.
def emitir_voto(dui, candidato, clave_publica):
    if not estado_eleccion()["abierta"]:
        return False, "La votación ya fue cerrada.", None, None

    if limpiar_dui(dui) == "":
        return False, "Escribe tu número de DUI.", None, None

    if not dui_valido(dui):
        return False, "El DUI no es válido. Revisa que tenga el formato 00000000-0.", None, None

    if candidato not in CANDIDATOS:
        return False, "Ese candidato no existe.", None, None

    paquete, pasos = cripto.cifrar_voto(candidato, clave_publica)

    # desde revisar si ya voto hasta marcarlo, solo puede pasar una persona
    with candado:
        if not estado_eleccion()["abierta"]:
            return False, "La votación ya fue cerrada.", None, None

        if ya_voto(dui):
            return False, "Este DUI ya votó. No se puede votar dos veces.", None, None

        # primero lo marco y despues guardo la papeleta. Si algo fallara en
        # medio, la persona pierde su voto pero no puede votar dos veces
        marcar_como_votante(dui)
        entrada = guardar_en_urna(paquete)

    return True, "Tu voto fue emitido y guardado cifrado en la urna.", pasos, entrada


def verificar_integridad():
    # revisa que ninguna papeleta haya sido cambiada desde que se guardo
    malas = []
    for entrada in leer_urna():
        if sello_de_entrada(entrada) != entrada.get("sello"):
            malas.append(entrada["papeleta"])
    return malas


# ---------- escrutinio ----------

def escrutinio(clave_privada):
    urna = leer_urna()

    # revuelvo las papeletas antes de abrirlas, asi el orden en que se
    # votó no da pistas de quien voto por quien
    papeletas = urna[:]
    secrets.SystemRandom().shuffle(papeletas)

    # empiezo todos los candidatos en cero
    conteo = {}
    for candidato in CANDIDATOS:
        conteo[candidato] = 0
    detalle = []
    errores = []

    for entrada in papeletas:
        if sello_de_entrada(entrada) != entrada.get("sello"):
            errores.append(entrada["papeleta"] + ": el sello no coincide")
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

        # en el detalle no va el codigo de papeleta. Si fuera, el votante
        # podria ensenarle su comprobante a alguien y probar por quien voto
        detalle.append(voto)

    return {
        "conteo": conteo,
        "detalle": detalle,
        "errores": errores,
        "registrados": len(urna),
        "contados": sum(conteo.values()),
        "votantes": total_votantes(),
    }
