# Pruebas del sistema. Se corre con:  python pruebas.py
#
# Primero se hacen 24 combinaciones de voto y clave (6 claves x 4 candidatos)
# para ver que lo que se cifra se recupera igual. Despues se prueban las
# situaciones que pide el proyecto: votar, votar dos veces, guardar cifrado,
# descifrar, cerrar la eleccion y comparar los conteos. Al final se repiten
# los ataques de la revision de seguridad.
#
# Las partes 2 y 3 usan la base de datos MySQL sistema_votacion_prueba,
# no la real. Necesitan datos/bd.ini (ver el documento de comandos).

import os
import shutil
import secrets
import threading
from datetime import datetime, timedelta

import pymysql

import cripto
import urna
import base_datos


CANDIDATOS = ["Pablo Palacios", "Salvador Ardón", "Walter Flores", "Derian Reyes"]

# para no tocar la eleccion real, las pruebas usan otra base de datos
# y otra carpeta para las claves
base_datos.NOMBRE_BASE = "sistema_votacion_prueba"
CARPETA_PRUEBA = os.path.join(cripto.CARPETA_BASE, "datos_prueba")
cripto.CARPETA_CLAVES = CARPETA_PRUEBA
cripto.RUTA_SECRETO = os.path.join(CARPETA_PRUEBA, "secreto.key")

# aqui voy guardando True o False por cada prueba
resultados = []


def revisar(nombre, condicion):
    resultados.append(condicion)
    if condicion:
        print("  OK     " + nombre)
    else:
        print("  FALLO  " + nombre)


def dui_al_azar():
    # un DUI valido que casi seguro no esta registrado
    numeros = "%08d" % secrets.randbelow(10 ** 8)
    suma = 0
    peso = 9
    for digito in numeros:
        suma += int(digito) * peso
        peso -= 1
    return numeros + "-" + str((10 - suma % 10) % 10)


# Crea una eleccion nueva con los 4 candidatos.
# Devuelve el id de la eleccion y un diccionario nombre -> id del candidato.
def eleccion_de_prueba(publica):
    ahora = datetime.now()
    _, _, id_eleccion = base_datos.crear_eleccion(
        "Prueba " + secrets.token_hex(4), ahora - timedelta(minutes=1),
        ahora + timedelta(hours=1), cripto.huella_clave_publica(publica))
    ids = {}
    for nombre in CANDIDATOS:
        ids[nombre] = base_datos.registrar_candidato(id_eleccion, nombre, "Representante", "Lista")
    return id_eleccion, ids


# Intenta una sentencia SQL como el usuario de la aplicacion (operador).
# Devuelve True si MySQL la rechazo.
def rechazada(sql, parametros=()):
    conexion = base_datos.conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
        return False
    except pymysql.err.MySQLError:
        return True
    finally:
        conexion.close()


def veces_en_auditoria(accion):
    filas = base_datos.consultar("SELECT COUNT(*) AS n FROM auditoria WHERE accion = %s", (accion,))
    return filas[0]["n"]

# ---------------------------------------------------------------------
# Parte 1: combinaciones de voto y clave
# ---------------------------------------------------------------------
print("Parte 1: combinaciones de voto y clave")
print()

numero = 0
for juego in range(1, 7):
    # en cada vuelta se crea un par de claves nuevo
    privada, publica = cripto.generar_claves()

    for candidato in CANDIDATOS:
        numero += 1
        paquete, pasos = cripto.cifrar_voto(candidato, publica)
        recuperado = cripto.descifrar_voto(paquete, privada)

        print(str(numero) + ". clave " + str(juego) + ", voto: " + candidato)
        print("   cifrado: " + pasos["voto_cifrado_hex"][:40] + "...")
        revisar("descifrado: " + recuperado, recuperado == candidato)

print()
print("El mismo voto cifrado dos veces da resultados distintos")
privada, publica = cripto.generar_claves()
p1, _ = cripto.cifrar_voto("Pablo Palacios", publica)
p2, _ = cripto.cifrar_voto("Pablo Palacios", publica)
revisar("los dos cifrados son diferentes", p1["voto_cifrado"] != p2["voto_cifrado"])

print("Una clave privada equivocada no puede abrir el voto")
otra_privada, _ = cripto.generar_claves()
try:
    cripto.descifrar_voto(p1, otra_privada)
    revisar("la clave equivocada es rechazada", False)
except Exception:
    revisar("la clave equivocada es rechazada", True)

print("Si alguien cambia el voto cifrado, AES-GCM lo detecta")
alterado = dict(p1)
datos = bytearray(cripto.desde_base64(alterado["voto_cifrado"]))
datos[0] = (datos[0] + 1) % 256   # le cambio el primer byte
alterado["voto_cifrado"] = cripto.a_base64(bytes(datos))
try:
    cripto.descifrar_voto(alterado, privada)
    revisar("el cambio es detectado", False)
except Exception:
    revisar("el cambio es detectado", True)



# ---------------------------------------------------------------------
# Parte 2: situaciones de la eleccion
# ---------------------------------------------------------------------
print()
print("Parte 2: situaciones de la eleccion")
print()

privada, publica = cripto.generar_claves()
id_eleccion, ids = eleccion_de_prueba(publica)

# los 9 DUI de prueba se registran como votantes
# (si ya estaban de una prueba anterior, MySQL dice que ya existen)
DUI_DE_PRUEBA = ["52601815-7", "90830166-1", "13186091-3", "39099603-2", "08246281-4",
                 "94821993-5", "51819093-7", "78657975-9", "78778932-3"]
for dui in DUI_DE_PRUEBA:
    base_datos.registrar_votante(dui, "Estudiante", "De Prueba", "Sistemas", "prueba@ejemplo.com")

print("1. Emision de un voto valido")
ok, mensaje, pasos, entrada = urna.emitir_voto("52601815-7", ids["Salvador Ardón"], publica, id_eleccion)
print("   " + mensaje)
revisar("el voto fue aceptado", ok)

print("2. Intento de votar dos veces con el mismo DUI")
rechazos_antes = veces_en_auditoria("Voto rechazado")
ok, mensaje, _, _ = urna.emitir_voto("52601815-7", ids["Pablo Palacios"], publica, id_eleccion)
print("   " + mensaje)
revisar("el segundo voto fue rechazado", not ok)
revisar("y el intento quedo en la auditoria", veces_en_auditoria("Voto rechazado") == rechazos_antes + 1)
ultimo = base_datos.consultar("SELECT detalle FROM auditoria WHERE accion = 'Voto rechazado' "
                              "ORDER BY id_auditoria DESC LIMIT 1")[0]["detalle"]
print("   auditoria: " + ultimo)
revisar("la auditoria guarda el motivo pero no el DUI", "ya votó" in ultimo and "52601815" not in ultimo)
ok, mensaje, _, _ = urna.emitir_voto(" 526018157 ", ids["Pablo Palacios"], publica, id_eleccion)
revisar("tambien se rechaza escrito sin guion", not ok)
revisar("en la urna sigue habiendo 1 voto", urna.total_votos(id_eleccion) == 1)

print("   DUI con errores")
ok, mensaje, _, _ = urna.emitir_voto("52601815-3", ids["Pablo Palacios"], publica, id_eleccion)
print("   " + mensaje)
revisar("DUI con el digito verificador equivocado es rechazado", not ok)
ok, mensaje, _, _ = urna.emitir_voto("1234", ids["Pablo Palacios"], publica, id_eleccion)
revisar("DUI incompleto es rechazado", not ok)
ok, mensaje, _, _ = urna.emitir_voto(dui_al_azar(), ids["Pablo Palacios"], publica, id_eleccion)
print("   " + mensaje)
revisar("DUI que no esta registrado como votante es rechazado", not ok)
revisar("los 5 intentos rechazados quedaron en la auditoria",
        veces_en_auditoria("Voto rechazado") == rechazos_antes + 5)
antes = veces_en_auditoria("Registro de votante rechazado")
base_datos.registrar_votante("52601815-7", "Repetido", "Repetido", "Sistemas", "r@ejemplo.com")
revisar("registrar un DUI repetido queda en la auditoria",
        veces_en_auditoria("Registro de votante rechazado") == antes + 1)

print("3. Almacenamiento de un voto cifrado")
fila = base_datos.consultar("SELECT * FROM votos WHERE id_eleccion = %s", (id_eleccion,))[0]
texto_voto = str(fila)
fila_votante = base_datos.consultar("SELECT * FROM votantes WHERE id_votante = "
                                    "(SELECT MIN(id_votante) FROM votantes)")[0]
print("   voto guardado: " + fila["voto_cifrado"])
revisar("el nombre del candidato no aparece en la tabla votos", "Salvador" not in texto_voto)
revisar("el numero del candidato no aparece en claro", fila["voto_bd"] != str(ids["Salvador Ardón"]).encode())
revisar("el DUI no aparece en la tabla votos", "52601815" not in texto_voto)
revisar("el DUI esta cifrado en la tabla votantes", b"52601815" not in fila_votante["dui_cifrado"])
revisar("el correo esta cifrado en la tabla votantes", b"@" not in fila_votante["correo_cifrado"])
# con SHA-256 solo, cualquiera podria sacar el hash del DUI y buscarlo
huellas = [f["huella_dui"] for f in base_datos.consultar("SELECT huella_dui FROM votantes")]
revisar("tampoco aparece su SHA-256 simple", cripto.calcular_hash("52601815-7") not in huellas)

print("4. Descifrado correcto de un voto")
voto = cripto.descifrar_voto(entrada, privada)
print("   voto descifrado: candidato numero " + voto)
revisar("es igual al voto original", voto == pasos["voto_original"])

print("5. Finalizacion de la eleccion y resultados")
# meto mas votos para que el conteo tenga sentido
mas_votos = [
    ("90830166-1", "Pablo Palacios"),
    ("13186091-3", "Pablo Palacios"),
    ("39099603-2", "Walter Flores"),
    ("08246281-4", "Salvador Ardón"),
    ("94821993-5", "Pablo Palacios"),
    ("51819093-7", "Walter Flores"),
    ("78778932-3", "Derian Reyes"),
]
for dui, candidato in mas_votos:
    urna.emitir_voto(dui, ids[candidato], publica, id_eleccion)

base_datos.cerrar_eleccion(id_eleccion)
ok, mensaje, _, _ = urna.emitir_voto("78657975-9", ids["Pablo Palacios"], publica, id_eleccion)
revisar("despues de cerrar ya no se puede votar", not ok)

resultado = urna.escrutinio(id_eleccion, privada)
for candidato in resultado["conteo"]:
    print("   " + candidato + ": " + str(resultado["conteo"][candidato]) + " votos")
esperado = {"Pablo Palacios": 3, "Salvador Ardón": 2, "Walter Flores": 2, "Derian Reyes": 1}
revisar("el conteo es el esperado", resultado["conteo"] == esperado)
revisar("el conteo de MySQL (capa 2) es igual", resultado["conteo_bd"] == esperado)

print("6. Votos registrados contra votos contados")
print("   votantes: " + str(resultado["votantes"]) +
      ", en la urna: " + str(resultado["registrados"]) +
      ", contados: " + str(resultado["contados"]))
revisar("los tres numeros coinciden",
        resultado["votantes"] == resultado["registrados"] == resultado["contados"])

print("7. Integridad con sello HMAC")
revisar("la urna esta intacta", urna.verificar_integridad(id_eleccion) == [])
antes = base_datos.consultar("SELECT voto_cifrado FROM votos WHERE id_eleccion = %s ORDER BY id_voto",
                             (id_eleccion,))
intentos_antes = veces_en_auditoria("Intento de modificación de voto")
# el trigger no da error: anota el intento y deja el voto como estaba
conexion = base_datos.conectar()
with conexion.cursor() as cursor:
    cambiadas = cursor.execute("UPDATE votos SET voto_cifrado = CONCAT('X', voto_cifrado) WHERE id_eleccion = %s",
                               (id_eleccion,))
conexion.close()
despues = base_datos.consultar("SELECT voto_cifrado FROM votos WHERE id_eleccion = %s ORDER BY id_voto",
                               (id_eleccion,))
revisar("MySQL no deja modificar una papeleta (0 filas cambiadas)", cambiadas == 0 and antes == despues)
revisar("y el intento queda en la auditoria (uno por cada papeleta)",
        veces_en_auditoria("Intento de modificación de voto") == intentos_antes + len(antes))


# ---------------------------------------------------------------------
# Parte 3: ataques que salieron en la revision de seguridad
# ---------------------------------------------------------------------
print()
print("Parte 3: ataques de la revision de seguridad")
print()
id_eleccion, ids = eleccion_de_prueba(publica)
nuevos = []
for i in range(6):
    dui = dui_al_azar()
    base_datos.registrar_votante(dui, "Ataque", str(i), "Sistemas", "ataque@ejemplo.com")
    nuevos.append(dui)

print("8. Muchos votos con el mismo DUI al mismo tiempo")
aceptados = []
rechazos_antes = veces_en_auditoria("Voto rechazado")


def votar_a_la_vez():
    ok, _, _, _ = urna.emitir_voto(nuevos[0], ids["Walter Flores"], publica, id_eleccion)
    aceptados.append(ok)


hilos = []
for i in range(20):
    hilos.append(threading.Thread(target=votar_a_la_vez))
for hilo in hilos:
    hilo.start()
for hilo in hilos:
    hilo.join()
print("   de 20 envios se aceptaron: " + str(aceptados.count(True)))
revisar("solo se acepto un voto", aceptados.count(True) == 1)
revisar("los 19 rechazados quedaron en la auditoria",
        veces_en_auditoria("Voto rechazado") == rechazos_antes + 19)
participacion = base_datos.participacion(id_eleccion)
revisar("hay 1 papeleta y 1 votante",
        participacion["votos_en_urna"] == 1 and participacion["participaron"] == 1)

print("9. Votantes y papeletas sin el orden de llegada")
for dui in nuevos[1:]:
    urna.emitir_voto(dui, ids["Derian Reyes"], publica, id_eleccion)
columnas = []
for tabla in ["votos", "participaciones"]:
    for fila in base_datos.consultar("SHOW COLUMNS FROM " + tabla):
        columnas.append(fila["Type"])
revisar("votos y participaciones no guardan fecha ni hora",
        not any("date" in tipo or "time" in tipo for tipo in columnas))
papeletas = [p["papeleta"] for p in urna.leer_urna(id_eleccion)]
revisar("las papeletas salen ordenadas por su codigo al azar", papeletas == sorted(papeletas))

print("10. Papeleta falsa metida a mano en la urna")
# el atacante tiene la clave publica, asi que puede cifrar un voto valido,
# pero MySQL no acepta un voto que no venga de un votante
falso, _ = cripto.cifrar_voto(str(ids["Walter Flores"]), publica)
revisar("la papeleta falsa es rechazada",
        rechazada("INSERT INTO votos VALUES (%s, %s, %s, %s, %s, 'x', %s, 'x')",
                  (secrets.token_hex(16), id_eleccion, falso["nonce"], falso["voto_cifrado"],
                   falso["clave_envuelta"], "0" * 64)))

print("11. Papeleta copiada (duplicada)")
copia = base_datos.consultar("SELECT * FROM votos WHERE id_eleccion = %s LIMIT 1", (id_eleccion,))[0]
revisar("la copia es rechazada",
        rechazada("INSERT INTO votos VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                  (copia["id_voto"], copia["id_eleccion"], copia["nonce"], copia["voto_cifrado"],
                   copia["clave_envuelta"], copia["voto_bd"], copia["hash"], copia["firma"])))

print("12. Papeleta borrada")
revisar("el usuario de la aplicacion no puede borrar votos",
        rechazada("DELETE FROM votos WHERE id_eleccion = %s", (id_eleccion,)))
revisar("ni borrar quien voto para votar otra vez",
        rechazada("DELETE FROM participaciones WHERE id_eleccion = %s", (id_eleccion,)))

base_datos.cerrar_eleccion(id_eleccion)
resultado = urna.escrutinio(id_eleccion, privada)
revisar("despues de los ataques el escrutinio cuadra",
        resultado["contados"] == 6 and resultado["coinciden_capas"] and resultado["errores"] == [])


# ---------------------------------------------------------------------
print()
print("Pruebas aprobadas: " + str(resultados.count(True)) + " de " + str(len(resultados)))

# borro la carpeta de prueba
shutil.rmtree(CARPETA_PRUEBA, ignore_errors=True)
