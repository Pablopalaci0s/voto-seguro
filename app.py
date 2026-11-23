# Servidor web del sistema de votacion, hecho con Flask.
# Para abrirlo:  python app.py   y luego entrar a http://127.0.0.1:8000
#
# Este archivo solo se encarga de las paginas. La criptografia esta en
# cripto.py y el manejo de la urna en urna.py.

import os
import json

from flask import Flask, render_template, request, redirect, url_for, session, flash

import cripto
import urna


app = Flask(__name__)

# Flask necesita una clave para guardar datos de la sesion (como el ultimo voto)
app.secret_key = os.urandom(24)


def obtener_claves():
    # si es la primera vez que se abre, se crean las claves y la eleccion
    privada, publica = cripto.cargar_claves()
    if privada is None:
        privada, publica = cripto.generar_claves()
        cripto.guardar_claves(privada, publica)
        urna.iniciar_eleccion()
    return privada, publica


@app.context_processor
def datos_generales():
    # estas variables estan disponibles en todas las plantillas
    privada, publica = obtener_claves()
    return {
        "eleccion": urna.estado_eleccion(),
        "total_urna": urna.total_votos(),
        "huella_clave": cripto.huella_clave_publica(publica),
        # si alguien pone static/logo.png, se usa ese logo en el encabezado
        "hay_logo": os.path.exists(os.path.join(app.static_folder, "logo.png")),
    }


# ---------------------------------------------------------------------
# VOTAR
# ---------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
def votar():
    privada, publica = obtener_claves()

    if request.method == "POST":
        dui = request.form.get("dui", "")
        candidato = request.form.get("candidato")

        if candidato is None:
            flash("Selecciona un candidato antes de votar.", "error")
            return redirect(url_for("votar"))

        ok, mensaje, pasos, entrada = urna.emitir_voto(dui, candidato, publica)

        if not ok:
            flash(mensaje, "error")
            return redirect(url_for("votar"))

        # guardo lo necesario para mostrar el recorrido en la siguiente pagina
        session["ultimo_voto"] = {"pasos": pasos, "entrada": entrada}
        return redirect(url_for("recorrido"))

    return render_template("votar.html", candidatos=urna.CANDIDATOS)


# ---------------------------------------------------------------------
# RECORRIDO DEL VOTO (se muestra justo despues de votar)
# ---------------------------------------------------------------------
@app.route("/recorrido")
def recorrido():
    voto = session.get("ultimo_voto")
    if voto is None:
        return redirect(url_for("votar"))

    privada, publica = obtener_claves()
    pasos = voto["pasos"]
    entrada = voto["entrada"]

    # aqui se hace el descifrado de verdad para comprobar que funciona
    descifrado = cripto.descifrar_voto(entrada, privada)

    return render_template(
        "recorrido.html",
        pasos=pasos,
        entrada=entrada,
        entrada_json=json.dumps(entrada, indent=2),
        descifrado=descifrado,
        coincide=(descifrado == pasos["voto_original"]),
    )


# ---------------------------------------------------------------------
# URNA
# ---------------------------------------------------------------------
@app.route("/urna")
def ver_urna():
    malas = None
    # si se presiono el boton de verificar, viene ?verificar=1 en la direccion
    if request.args.get("verificar"):
        malas = urna.verificar_integridad()

    return render_template(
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
        return render_template("escrutinio.html", resultado=None)

    privada, publica = obtener_claves()
    resultado = urna.escrutinio(privada)

    # porcentajes para dibujar las barras
    total = resultado["contados"]
    porcentajes = {}
    for candidato, votos in resultado["conteo"].items():
        porcentajes[candidato] = round(votos * 100 / total) if total > 0 else 0

    mayor = max(resultado["conteo"].values())
    ganadores = [c for c, v in resultado["conteo"].items() if v == mayor and v > 0]

    cuadra = resultado["registrados"] == resultado["contados"] == resultado["votantes"]

    return render_template(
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
    urna.cerrar_eleccion()
    return redirect(url_for("escrutinio"))


# ---------------------------------------------------------------------
# ADMINISTRACION
# ---------------------------------------------------------------------
@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if request.form.get("confirmar") != "si":
            flash("Marca la casilla de confirmación para reiniciar.", "error")
        else:
            # claves nuevas = urna nueva, porque las viejas ya no se podrian abrir
            privada, publica = cripto.generar_claves()
            cripto.guardar_claves(privada, publica)
            urna.iniciar_eleccion()
            session.pop("ultimo_voto", None)
            flash("Se generaron claves nuevas y la elección empezó de cero.", "ok")
        return redirect(url_for("admin"))

    with open(cripto.RUTA_PUBLICA, "r") as f:
        clave_publica = f.read()
    return render_template("admin.html", clave_publica=clave_publica)


if __name__ == "__main__":
    print("Abre en el navegador:  http://127.0.0.1:8000")
    app.run(port=8000, debug=True)
