# Pruebas del sistema. Se corre con:  python pruebas.py
#
# Hace dos cosas:
#   A) 18 combinaciones de voto + clave (6 pares de claves x 3 candidatos)
#      para comprobar que lo que se cifra se recupera igual.
#   B) Las situaciones que pide el proyecto: voto valido, votar dos veces,
#      guardar cifrado, descifrar, cerrar la eleccion y comparar conteos.
#
# Todo lo que sale en pantalla tambien se guarda en evidencias/resultado_pruebas.txt

import os
import json
import shutil
from datetime import datetime

import cripto
import urna


# para no tocar la eleccion real, las pruebas usan otra carpeta
CARPETA_PRUEBA = os.path.join(cripto.CARPETA_BASE, "datos_prueba")
urna.CARPETA_DATOS = CARPETA_PRUEBA
urna.RUTA_VOTANTES = os.path.join(CARPETA_PRUEBA, "votantes.json")
urna.RUTA_URNA = os.path.join(CARPETA_PRUEBA, "urna.json")
urna.RUTA_ELECCION = os.path.join(CARPETA_PRUEBA, "eleccion.json")

lineas = []
aprobadas = 0
fallidas = 0


def escribir(texto=""):
    print(texto)
    lineas.append(texto)


def revisar(nombre, condicion):
    global aprobadas, fallidas
    if condicion:
        aprobadas += 1
        escribir("  [OK]    " + nombre)
    else:
        fallidas += 1
        escribir("  [FALLO] " + nombre)


escribir("PRUEBAS DEL SISTEMA DE VOTACION - " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
escribir("Algoritmo: RSA-OAEP (2048 bits) + AES-GCM (256 bits)")
escribir("=" * 70)


# ---------------------------------------------------------------------
# A) 18 combinaciones de votos y claves
# ---------------------------------------------------------------------
escribir()
escribir("A) 18 COMBINACIONES DE VOTO Y CLAVE")
escribir("-" * 70)

numero = 0
for juego in range(1, 7):
    privada, publica = cripto.generar_claves()
    huella = cripto.huella_clave_publica(publica)

    for candidato in urna.CANDIDATOS:
        numero += 1
        paquete, pasos = cripto.cifrar_voto(candidato, publica)
        recuperado = cripto.descifrar_voto(paquete, privada)

        escribir("#%02d  clave %d (%s)  voto: %s" % (numero, juego, huella, candidato))
        escribir("     cifrado: " + pasos["voto_cifrado_hex"][:40] + "...")
        revisar("descifrado = '" + recuperado + "'", recuperado == candidato)

escribir()
escribir("Prueba extra: el mismo voto cifrado dos veces da resultados distintos")
privada, publica = cripto.generar_claves()
p1, _ = cripto.cifrar_voto("Ana Martínez", publica)
p2, _ = cripto.cifrar_voto("Ana Martínez", publica)
revisar("los dos cifrados son diferentes", p1["voto_cifrado"] != p2["voto_cifrado"])

escribir()
escribir("Prueba extra: una clave privada equivocada no puede abrir el voto")
otra_privada, _ = cripto.generar_claves()
try:
    cripto.descifrar_voto(p1, otra_privada)
    revisar("la clave equivocada es rechazada", False)
except Exception:
    revisar("la clave equivocada es rechazada", True)

escribir()
escribir("Prueba extra: si alguien modifica el voto cifrado, AES-GCM lo detecta")
alterado = dict(p1)
bytes_cifrados = bytearray(cripto.desde_base64(alterado["voto_cifrado"]))
bytes_cifrados[0] = bytes_cifrados[0] ^ 1   # cambio un solo bit
alterado["voto_cifrado"] = cripto.a_base64(bytes(bytes_cifrados))
try:
    cripto.descifrar_voto(alterado, privada)
    revisar("el cambio es detectado", False)
except Exception:
    revisar("el cambio es detectado", True)


# ---------------------------------------------------------------------
# B) Situaciones obligatorias
# ---------------------------------------------------------------------
escribir()
escribir("B) SITUACIONES DE LA ELECCION")
escribir("-" * 70)

privada, publica = cripto.generar_claves()
urna.iniciar_eleccion()

escribir("1. Emision de un voto valido")
ok, mensaje, pasos, entrada = urna.emitir_voto("PP24001", "Carlos Rivera", publica)
escribir("   respuesta: " + mensaje)
revisar("el voto fue aceptado", ok)

escribir("2. Intento de votar dos veces con el mismo carnet")
ok2, mensaje2, _, _ = urna.emitir_voto("PP24001", "Ana Martínez", publica)
escribir("   respuesta: " + mensaje2)
revisar("el segundo voto fue rechazado", not ok2)
ok3, mensaje3, _, _ = urna.emitir_voto(" pp-24001 ", "Ana Martínez", publica)
revisar("tambien se rechaza escrito con guion y minusculas", not ok3)
revisar("en la urna sigue habiendo 1 voto", urna.total_votos() == 1)

escribir("3. Almacenamiento de un voto cifrado")
with open(urna.RUTA_URNA, "r", encoding="utf-8") as f:
    texto_urna = f.read()
escribir("   papeleta guardada: " + json.dumps(urna.leer_urna()[0])[:90] + "...")
revisar("el nombre del candidato no aparece en urna.json", "Carlos Rivera" not in texto_urna)
revisar("el carnet no aparece en urna.json", "PP24001" not in texto_urna)
with open(urna.RUTA_VOTANTES, "r", encoding="utf-8") as f:
    texto_votantes = f.read()
revisar("el carnet no aparece en texto plano en votantes.json", "PP24001" not in texto_votantes)

escribir("4. Descifrado correcto de un voto")
voto = cripto.descifrar_voto(entrada, privada)
escribir("   voto descifrado: " + voto)
revisar("el voto descifrado es igual al original", voto == pasos["voto_original"])

escribir("5. Finalizacion de la eleccion y resultados")
# metemos mas votos para que el conteo tenga sentido
mas_votos = [
    ("PP24002", "Ana Martínez"), ("PP24003", "Ana Martínez"),
    ("PP24004", "Lucía Hernández"), ("PP24005", "Carlos Rivera"),
    ("PP24006", "Ana Martínez"), ("PP24007", "Lucía Hernández"),
]
for carnet, candidato in mas_votos:
    urna.emitir_voto(carnet, candidato, publica)

urna.cerrar_eleccion()
okc, mensajec, _, _ = urna.emitir_voto("PP24099", "Ana Martínez", publica)
revisar("despues de cerrar ya no se puede votar", not okc)

resultado = urna.escrutinio(privada)
for candidato, votos in resultado["conteo"].items():
    escribir("   %-18s %d votos" % (candidato, votos))
esperado = {"Ana Martínez": 3, "Carlos Rivera": 2, "Lucía Hernández": 2}
revisar("el conteo es el esperado", resultado["conteo"] == esperado)

escribir("6. Votos registrados vs votos contados")
escribir("   votantes: %d | en la urna: %d | contados: %d"
         % (resultado["votantes"], resultado["registrados"], resultado["contados"]))
revisar("los tres numeros coinciden",
        resultado["votantes"] == resultado["registrados"] == resultado["contados"])

escribir("7. Integridad con hash SHA-256")
revisar("la urna esta intacta", urna.verificar_integridad() == [])
papeletas = urna.leer_urna()
original = papeletas[0]["voto_cifrado"]
letra_nueva = "B" if original[0] == "A" else "A"   # cambio la primera letra por otra
papeletas[0]["voto_cifrado"] = letra_nueva + original[1:]
urna.escribir_json(urna.RUTA_URNA, papeletas)
revisar("al modificar una papeleta el hash lo detecta", len(urna.verificar_integridad()) == 1)


# ---------------------------------------------------------------------
escribir()
escribir("=" * 70)
escribir("RESUMEN: %d pruebas aprobadas, %d fallidas" % (aprobadas, fallidas))

shutil.rmtree(CARPETA_PRUEBA, ignore_errors=True)

carpeta_evidencias = os.path.join(cripto.CARPETA_BASE, "evidencias")
os.makedirs(carpeta_evidencias, exist_ok=True)
with open(os.path.join(carpeta_evidencias, "resultado_pruebas.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(lineas) + "\n")
