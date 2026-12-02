# Servidor web del sistema de votacion, hecho con Flask.
# Para abrirlo:  python app.py   y luego entrar a http://127.0.0.1:8000
#
# Este archivo solo se encarga de las paginas. La criptografia esta en
# cripto.py y el manejo de la urna en urna.py.

import os
import hmac
import json
from datetime import datetime

from flask import Flask, render_template, request, redirect, make_response

import cripto
import urna


app = Flask(__name__)

# contraseña del tribunal para cerrar o reiniciar la eleccion.
# Se puede cambiar antes de abrir la app con:
#   export VOTO_CLAVE_ADMIN="otra-clave"
CLAVE_ADMIN = os.environ.get("VOTO_CLAVE_ADMIN", "tribunal2026")


def clave_correcta(escrita):
    # compare_digest compara sin dar pistas por el tiempo que tarda
    return hmac.compare_digest(escrita.encode("utf-8"), CLAVE_ADMIN.encode("utf-8"))


def obtener_claves():
    # si es la primera vez que se abre, se crean las claves y la eleccion
    privada, publica = cripto.cargar_claves()
    if privada is None:
        privada, publica = cripto.generar_claves()
        cripto.guardar_claves(privada, publica)
        urna.iniciar_eleccion()
    return privada, publica


def mostrar(plantilla, **datos):
    # todas las paginas necesitan estos datos para el encabezado y el pie,
    # asi que los agrego aqui y no tengo que repetirlos en cada ruta
    privada, publica = obtener_claves()
    datos["eleccion"] = urna.estado_eleccion()
    datos["total_urna"] = urna.total_votos()
    datos["huella_clave"] = cripto.huella_clave_publica(publica)
    datos["pagina"] = plantilla
    return render_template(plantilla, **datos)


# ---------------------------------------------------------------------
# VOTAR
# ---------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
def votar():
    if request.method == "GET":
        return mostrar("votar.html", candidatos=urna.CANDIDATOS)

    # si llega aqui es porque presionaron el boton de votar
    privada, publica = obtener_claves()
    dui = request.form.get("dui", "")
    candidato = request.form.get("candidato")

    if candidato is None:
        return mostrar("votar.html", candidatos=urna.CANDIDATOS,
                       error="Selecciona un candidato antes de votar.")

    ok, mensaje, pasos, entrada = urna.emitir_voto(dui, candidato, publica)

    if not ok:
        return mostrar("votar.html", candidatos=urna.CANDIDATOS, error=mensaje)

    # el voto se guardo bien, ahora muestro su recorrido.
    # aqui se descifra de verdad para comprobar que funciona
    descifrado = cripto.descifrar_voto(entrada, privada)

    pagina = mostrar(
        "recorrido.html",
        pasos=pasos,
        entrada=entrada,
        entrada_json=json.dumps(entrada, indent=2),
        descifrado=descifrado,
        coincide=(descifrado == pasos["voto_original"]),
        hora=datetime.now().strftime("%d/%m/%Y %H:%M"),
    )

    # no-store le dice al navegador que no guarde esta pagina. Si la
    # guardara, el siguiente votante podria regresar y ver el voto anterior
    respuesta = make_response(pagina)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


# ---------------------------------------------------------------------
# URNA
# ---------------------------------------------------------------------
@app.route("/urna")
def ver_urna():
    malas = None
    # si se presiono el boton de verificar, viene ?verificar=1 en la direccion
    if request.args.get("verificar"):
        malas = urna.verificar_integridad()

    return mostrar(
        "urna.html",
        papeletas=urna.leer_urna(),
        votantes=urna.total_votantes(),
        malas=malas,
    )


# ---------------------------------------------------------------------
# ESCRUTINIO
# ---------------------------------------------------------------------
@app.route("/escrutinio")
def escrutinio():
    if urna.estado_eleccion()["abierta"]:
        return mostrar("escrutinio.html", resultado=None)

    privada, publica = obtener_claves()
    resultado = urna.escrutinio(privada)

    # porcentajes para dibujar las barras
    total = resultado["contados"]
    porcentajes = {}
    for candidato, votos in resultado["conteo"].items():
        if total > 0:
            porcentajes[candidato] = round(votos * 100 / total)
        else:
            porcentajes[candidato] = 0

    # el que tenga mas votos gana (si hay varios con lo mismo, es empate)
    mayor = max(resultado["conteo"].values())
    ganadores = []
    for candidato, votos in resultado["conteo"].items():
        if votos == mayor and votos > 0:
            ganadores.append(candidato)

    cuadra = resultado["registrados"] == resultado["contados"] == resultado["votantes"]

    return mostrar(
        "escrutinio.html",
        resultado=resultado,
        porcentajes=porcentajes,
        ganadores=ganadores,
        mayor=mayor,
        cuadra=cuadra,
        candidatos=urna.CANDIDATOS,
    )


@app.route("/cerrar", methods=["POST"])
def cerrar():
    if not clave_correcta(request.form.get("clave", "")):
        return mostrar("escrutinio.html", resultado=None,
                       error="Contraseña del tribunal incorrecta.")
    urna.cerrar_eleccion()
    return redirect("/escrutinio")


# ---------------------------------------------------------------------
# ADMINISTRACION
# ---------------------------------------------------------------------
@app.route("/admin", methods=["GET", "POST"])
def admin():
    error = None
    aviso = None

    if request.method == "POST":
        if not clave_correcta(request.form.get("clave", "")):
            error = "Contraseña del tribunal incorrecta."
        elif request.form.get("confirmar") != "si":
            error = "Marca la casilla de confirmación para reiniciar."
        else:
            # claves nuevas = urna nueva, porque las viejas ya no se podrian abrir
            privada, publica = cripto.generar_claves()
            cripto.guardar_claves(privada, publica)
            cripto.generar_secreto()
            urna.iniciar_eleccion()
            aviso = "Se generaron claves nuevas y la elección empezó de cero."

    obtener_claves()
    with open(cripto.RUTA_PUBLICA, "r") as f:
        clave_publica = f.read()

    return mostrar("admin.html", clave_publica=clave_publica, error=error, aviso=aviso)


if __name__ == "__main__":
    print("Abre en el navegador:  http://127.0.0.1:8000")
    app.run(port=8000)
