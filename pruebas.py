# Pruebas del sistema. Se corre con:  python pruebas.py
#
# Primero se hacen 24 combinaciones de voto y clave (6 claves x 4 candidatos)
# para ver que lo que se cifra se recupera igual. Despues se prueban las
# situaciones que pide el proyecto: votar, votar dos veces, guardar cifrado,
# descifrar, cerrar la eleccion y comparar los conteos.

import os
import shutil
import threading

import cripto
import urna


# para no tocar la eleccion real, las pruebas usan otra carpeta
CARPETA_PRUEBA = os.path.join(cripto.CARPETA_BASE, "datos_prueba")
urna.CARPETA_DATOS = CARPETA_PRUEBA
urna.RUTA_VOTANTES = os.path.join(CARPETA_PRUEBA, "votantes.json")
urna.RUTA_URNA = os.path.join(CARPETA_PRUEBA, "urna.json")
urna.RUTA_ELECCION = os.path.join(CARPETA_PRUEBA, "eleccion.json")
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


# ---------------------------------------------------------------------
# Parte 1: combinaciones de voto y clave
# ---------------------------------------------------------------------
print("Parte 1: combinaciones de voto y clave")
print()

numero = 0
for juego in range(1, 7):
    # en cada vuelta se crea un par de claves nuevo
    privada, publica = cripto.generar_claves()

    for candidato in urna.CANDIDATOS:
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
urna.iniciar_eleccion()

print("1. Emision de un voto valido")
ok, mensaje, pasos, entrada = urna.emitir_voto("52601815-7", "Salvador Ardón", publica)
print("   " + mensaje)
revisar("el voto fue aceptado", ok)

print("2. Intento de votar dos veces con el mismo DUI")
ok, mensaje, _, _ = urna.emitir_voto("52601815-7", "Pablo Palacios", publica)
print("   " + mensaje)
revisar("el segundo voto fue rechazado", not ok)
ok, mensaje, _, _ = urna.emitir_voto(" 526018157 ", "Pablo Palacios", publica)
revisar("tambien se rechaza escrito sin guion", not ok)
revisar("en la urna sigue habiendo 1 voto", urna.total_votos() == 1)

print("   DUI con errores")
ok, mensaje, _, _ = urna.emitir_voto("52601815-3", "Pablo Palacios", publica)
print("   " + mensaje)
revisar("DUI con el digito verificador equivocado es rechazado", not ok)
ok, mensaje, _, _ = urna.emitir_voto("1234", "Pablo Palacios", publica)
revisar("DUI incompleto es rechazado", not ok)

print("3. Almacenamiento de un voto cifrado")
with open(urna.RUTA_URNA, "r", encoding="utf-8") as f:
    texto_urna = f.read()
with open(urna.RUTA_VOTANTES, "r", encoding="utf-8") as f:
    texto_votantes = f.read()
print("   voto guardado: " + urna.leer_urna()[0]["voto_cifrado"])
revisar("el nombre del candidato no aparece en urna.json", "Salvador" not in texto_urna)
revisar("el DUI no aparece en urna.json", "52601815" not in texto_urna)
revisar("el DUI no aparece en votantes.json", "52601815" not in texto_votantes)
# con SHA-256 solo, cualquiera podria sacar el hash del DUI y buscarlo
revisar("tampoco aparece su SHA-256 simple", cripto.calcular_hash("526018157") not in texto_votantes)

print("4. Descifrado correcto de un voto")
voto = cripto.descifrar_voto(entrada, privada)
print("   voto descifrado: " + voto)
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
    urna.emitir_voto(dui, candidato, publica)

urna.cerrar_eleccion()
ok, mensaje, _, _ = urna.emitir_voto("78657975-9", "Pablo Palacios", publica)
revisar("despues de cerrar ya no se puede votar", not ok)

resultado = urna.escrutinio(privada)
for candidato in resultado["conteo"]:
    print("   " + candidato + ": " + str(resultado["conteo"][candidato]) + " votos")
esperado = {"Pablo Palacios": 3, "Salvador Ardón": 2, "Walter Flores": 2, "Derian Reyes": 1}
revisar("el conteo es el esperado", resultado["conteo"] == esperado)

print("6. Votos registrados contra votos contados")
print("   votantes: " + str(resultado["votantes"]) +
      ", en la urna: " + str(resultado["registrados"]) +
      ", contados: " + str(resultado["contados"]))
revisar("los tres numeros coinciden",
        resultado["votantes"] == resultado["registrados"] == resultado["contados"])

print("7. Integridad con sello HMAC")
revisar("la urna esta intacta", urna.verificar_integridad() == [])
papeletas = urna.leer_urna()
papeletas[0]["voto_cifrado"] = "X" + papeletas[0]["voto_cifrado"]   # la modifico a proposito
urna.escribir_json(urna.RUTA_URNA, papeletas)
revisar("al modificar una papeleta el sello lo detecta", len(urna.verificar_integridad()) == 1)


# ---------------------------------------------------------------------
# Parte 3: ataques que salieron en la revision de seguridad
# ---------------------------------------------------------------------
print()
print("Parte 3: ataques de la revision de seguridad")
print()
urna.iniciar_eleccion()

print("8. Muchos votos con el mismo DUI al mismo tiempo")
aceptados = []


def votar_a_la_vez():
    ok, _, _, _ = urna.emitir_voto("90830166-1", "Walter Flores", publica)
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
revisar("hay 1 papeleta y 1 votante", urna.total_votos() == 1 and urna.total_votantes() == 1)

print("9. Lista de votantes sin el orden de llegada")
for dui in ["13186091-3", "39099603-2", "08246281-4", "94821993-5"]:
    urna.emitir_voto(dui, "Derian Reyes", publica)
votantes = urna.leer_json(urna.RUTA_VOTANTES, [])
revisar("los votantes estan ordenados, no en el orden en que votaron", votantes == sorted(votantes))

print("10. Papeleta falsa metida a mano en la urna")
# el atacante tiene la clave publica, asi que puede cifrar un voto valido,
# pero solo puede sacarle un SHA-256 normal porque no tiene la clave secreta
falso, _ = cripto.cifrar_voto("Walter Flores", publica)
falso["papeleta"] = "FALSA0000000"
falso["sello"] = cripto.calcular_hash(falso["papeleta"] + falso["nonce"] +
                                      falso["voto_cifrado"] + falso["clave_envuelta"])
papeletas = urna.leer_urna()
papeletas.append(falso)
urna.escribir_json(urna.RUTA_URNA, papeletas)
revisar("la papeleta falsa es detectada", urna.verificar_integridad() == ["FALSA0000000"])
urna.cerrar_eleccion()
resultado = urna.escrutinio(privada)
revisar("y no se cuenta en el escrutinio", resultado["contados"] == 5)


# ---------------------------------------------------------------------
print()
print("Pruebas aprobadas: " + str(resultados.count(True)) + " de " + str(len(resultados)))

# borro la carpeta de prueba
shutil.rmtree(CARPETA_PRUEBA, ignore_errors=True)
