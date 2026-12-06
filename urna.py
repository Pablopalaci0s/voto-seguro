# La urna electronica y el control de votantes.
#
# Todo se guarda en la base de datos MySQL sistema_votacion (ver esquema.sql
# y base_datos.py). Este archivo une las dos partes:
#   - cripto.py cifra el voto con RSA-OAEP + AES-GCM (capa 1) y le pone
#     un sello HMAC
#   - MySQL valida al votante, evita el doble voto, agrega la capa 2
#     (AES_ENCRYPT) y no deja modificar ni borrar los votos
#
# Ninguna tabla une al votante con su voto: "participaciones" dice quien
# ya voto y "votos" guarda las papeletas, sin fecha y en orden al azar.

import secrets
from datetime import datetime

import cripto
import base_datos


# ---------- estado de la eleccion ----------

# Devuelve la eleccion mas reciente con los datos que usan las paginas.
# "abierta" es True solo si esta activa y estamos entre la fecha de inicio
# y la de cierre.
def eleccion_actual():
    fila = base_datos.eleccion_actual()
    if fila is None:
        return {"id": None, "nombre": None, "abierta": False, "estado": None,
                "inicio": None, "cierre": None, "huella_clave": None,
                "segundos_para_abrir": 0, "segundos_para_cerrar": 0, "duracion": 0}

    ahora = datetime.now()
    abierta = (fila["estado"] == "Activo"
               and fila["fecha_inicio"] <= ahora <= fila["fecha_cierre"])

    # para el contador de la pagina principal. Se manda cuantos segundos
    # faltan (y no la hora) para que no importe la zona horaria ni si el
    # reloj de la computadora del votante esta mal
    segundos_para_abrir = max(0, int((fila["fecha_inicio"] - ahora).total_seconds()))
    segundos_para_cerrar = max(0, int((fila["fecha_cierre"] - ahora).total_seconds()))
    duracion = max(1, int((fila["fecha_cierre"] - fila["fecha_inicio"]).total_seconds()))

    return {
        "segundos_para_abrir": segundos_para_abrir,
        "segundos_para_cerrar": segundos_para_cerrar,
        "duracion": duracion,
        "id": fila["id_eleccion"],
        "nombre": fila["nombre"],
        "abierta": abierta,
        "estado": fila["estado"],
        "inicio": fila["fecha_inicio"].strftime("%d/%m/%Y %H:%M"),
        "cierre": fila["fecha_cierre"].strftime("%d/%m/%Y %H:%M"),
        "huella_clave": fila["huella_clave"],
    }


def total_votos(id_eleccion):
    if id_eleccion is None:
        return 0
    fila = base_datos.participacion(id_eleccion)
    if fila is None:
        return 0
    return fila["votos_en_urna"]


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
# Al votar lo revisa MySQL con fn_dui_valido, que hace la misma cuenta;
# esta version en Python la usan las pruebas.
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


def con_guion(dui):
    numeros = limpiar_dui(dui)
    return numeros[:8] + "-" + numeros[8:]


# ---------- la urna ----------

def contenido_de_entrada(entrada):
    return entrada["papeleta"] + entrada["nonce"] + entrada["voto_cifrado"] + entrada["clave_envuelta"]


def sello_de_entrada(entrada):
    # el sello se saca de las partes de la papeleta con HMAC. Con un hash
    # normal alguien podria meter una papeleta falsa y calcularle su hash,
    # pero sin la clave secreta del servidor no puede hacer un sello valido
    return cripto.calcular_sello(contenido_de_entrada(entrada))


def leer_urna(id_eleccion):
    papeletas = base_datos.leer_urna(id_eleccion)
    for entrada in papeletas:
        # en la tabla la columna se llama "firma"
        entrada["sello"] = entrada.pop("firma")
    return papeletas


# Hace todo el proceso de votar en la eleccion actual (o en la que se le diga).
# Devuelve: si salio bien, el mensaje, los pasos del cifrado y la papeleta.
#
# Aqui no se revisa si el DUI es valido, si esta registrado, si ya voto, si
# el candidato existe ni si la votacion esta abierta: todo eso lo revisa
# sp_emitir_voto en MySQL. Asi cada intento rechazado queda en la auditoria.
def emitir_voto(dui, id_candidato, clave_publica, id_eleccion=None):
    if id_eleccion is None:
        id_eleccion = eleccion_actual()["id"]
    if id_eleccion is None:
        return False, "Todavía no hay una elección.", None, None

    # capa 1: lo que se cifra es el numero del candidato
    paquete, pasos = cripto.cifrar_voto(str(id_candidato), clave_publica)
    # ===== INICIO DEMOSTRACION: en una eleccion real se borra este bloque completo =====
    # el nombre del candidato solo lo muestra el recorrido de recorrido.html
    for candidato in base_datos.leer_candidatos(id_eleccion):
        if candidato["id_candidato"] == id_candidato:
            pasos["candidato"] = candidato["nombre"]
    # ===== FIN DEMOSTRACION =====

    entrada = {
        # 128 bits al azar: no tiene nada del votante y no se puede adivinar
        "papeleta": secrets.token_hex(16),
        "nonce": paquete["nonce"],
        "voto_cifrado": paquete["voto_cifrado"],
        "clave_envuelta": paquete["clave_envuelta"],
    }
    entrada["hash"] = cripto.calcular_hash(contenido_de_entrada(entrada))
    entrada["sello"] = sello_de_entrada(entrada)

    # MySQL revisa que el DUI este registrado y que no haya votado, y guarda
    # la participacion y el voto en una sola transaccion. En la tabla, el
    # sello va en la columna "firma"
    para_guardar = dict(entrada)
    para_guardar["firma"] = entrada["sello"]
    # [:20] porque el parametro del procedimiento es de 20 caracteres
    ok, mensaje = base_datos.emitir_voto(con_guion(dui)[:20], id_eleccion, id_candidato, para_guardar)
    if not ok:
        return False, mensaje, None, None
    return True, mensaje, pasos, entrada


def verificar_integridad(id_eleccion):
    # revisa que ninguna papeleta haya sido cambiada desde que se guardo
    malas = []
    for entrada in leer_urna(id_eleccion):
        if sello_de_entrada(entrada) != entrada["sello"]:
            malas.append(entrada["papeleta"])
        elif cripto.calcular_hash(contenido_de_entrada(entrada)) != entrada["hash"]:
            malas.append(entrada["papeleta"])
    return malas


# ---------- escrutinio ----------

# Cuenta los votos dos veces, una por cada capa, y compara:
#   - la aplicacion abre la capa 1 con la clave privada RSA
#   - MySQL abre la capa 2 en la vista v_resultados
# Si alguien hubiera metido o cambiado votos, los dos conteos no cuadrarian.
def escrutinio(id_eleccion, clave_privada):
    nombres = {}
    conteo = {}
    for candidato in base_datos.leer_candidatos(id_eleccion):
        nombres[str(candidato["id_candidato"])] = candidato["nombre"]
        conteo[candidato["nombre"]] = 0

    urna = leer_urna(id_eleccion)

    # revuelvo las papeletas antes de abrirlas, asi el orden en que se
    # abren no da pistas de nada
    papeletas = urna[:]
    secrets.SystemRandom().shuffle(papeletas)

    detalle = []
    errores = []

    for entrada in papeletas:
        if sello_de_entrada(entrada) != entrada["sello"]:
            errores.append(entrada["papeleta"] + ": el sello no coincide")
            continue
        try:
            voto = cripto.descifrar_voto(entrada, clave_privada)
        except Exception:
            errores.append(entrada["papeleta"] + ": no se pudo descifrar")
            continue

        if voto in nombres:
            conteo[nombres[voto]] += 1
            # en el detalle no va el codigo de papeleta. Si fuera, el votante
            # podria ensenarle su comprobante a alguien y probar por quien voto
            detalle.append(nombres[voto])
        else:
            errores.append(entrada["papeleta"] + ": candidato desconocido")

    # conteo de la capa 2, hecho por MySQL
    conteo_bd = {}
    for fila in base_datos.resultados(id_eleccion):
        conteo_bd[fila["candidato"]] = fila["votos"]
    coinciden_capas = conteo_bd == conteo
    if not coinciden_capas:
        errores.append("El conteo de la aplicación no coincide con el de MySQL.")

    return {
        "conteo": conteo,
        "conteo_bd": conteo_bd,
        "coinciden_capas": coinciden_capas,
        "detalle": detalle,
        "errores": errores,
        "registrados": len(urna),
        "contados": sum(conteo.values()),
        "votantes": base_datos.participacion(id_eleccion)["participaron"],
    }
