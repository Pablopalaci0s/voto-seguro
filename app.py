# Servidor web del sistema de votacion, hecho con Flask.
# Para abrirlo:  python app.py   y luego entrar a http://127.0.0.1:8000
#
# Este archivo solo se encarga de las paginas. La criptografia esta en
# cripto.py, el manejo de la urna en urna.py y la base de datos MySQL
# en base_datos.py.

# ===== INICIO DEMOSTRACION: en una eleccion real se borra este bloque completo =====
import json
# ===== FIN DEMOSTRACION =====
from datetime import datetime

from flask import Flask, render_template, request, redirect, make_response

import cripto
import urna
import base_datos


app = Flask(__name__)


def obtener_claves():
    # si es la primera vez que se abre, se crean las claves RSA del tribunal
    privada, publica = cripto.cargar_claves()
    if privada is None:
        if cripto.CLAVES_FIJAS:
            raise RuntimeError("Faltan las claves RSA en " + cripto.CARPETA_CLAVES + ". En la nube hay que subirlas como Secret Files.")
        privada, publica = cripto.generar_claves()
        cripto.guardar_claves(privada, publica)
    return privada, publica


# Revisa el usuario y la contraseña del personal del tribunal contra la
# tabla "usuarios" y que su rol tenga permiso para lo que quiere hacer.
# Devuelve: si puede y el mensaje de error.
def personal_autorizado(roles_permitidos):
    usuario = base_datos.leer_usuario(request.form.get("usuario", ""))
    contrasena = request.form.get("clave", "")

    # el mismo mensaje para usuario o contraseña equivocados,
    # asi no se puede averiguar que usuarios existen.
    # Cada intento rechazado queda en la auditoria (nunca la contraseña)
    escrito = request.form.get("usuario", "")[:50]
    if usuario is None or not usuario["activo"]:
        base_datos.auditar("Acceso rechazado al tribunal", "usuarios", "usuario '" + escrito + "': no existe o está inactivo")
        return False, "Usuario o contraseña incorrectos."
    if not cripto.contrasena_correcta(contrasena, usuario["sal"], usuario["hash_contrasena"]):
        base_datos.auditar("Acceso rechazado al tribunal", "usuarios", "usuario '" + escrito + "': contraseña incorrecta")
        return False, "Usuario o contraseña incorrectos."
    if usuario["rol"] not in roles_permitidos:
        base_datos.auditar("Acceso rechazado al tribunal", "usuarios", "usuario '" + escrito + "': su rol " + usuario["rol"] + " no tiene permiso")
        return False, "Tu rol (" + usuario["rol"] + ") no puede hacer esta acción."
    return True, None


def mostrar(plantilla, **datos):
    # todas las paginas necesitan estos datos para el encabezado y el pie,
    # asi que los agrego aqui y no tengo que repetirlos en cada ruta
    privada, publica = obtener_claves()
    datos["eleccion"] = urna.eleccion_actual()
    datos["total_urna"] = urna.total_votos(datos["eleccion"]["id"])
    datos["huella_clave"] = cripto.huella_clave_publica(publica)
    datos["pagina"] = plantilla
    datos["base_de_prueba"] = base_datos.NOMBRE_BASE
    return render_template(plantilla, **datos)


def candidatos_actuales():
    eleccion = urna.eleccion_actual()
    if eleccion["id"] is None:
        return []
    return base_datos.leer_candidatos(eleccion["id"])


# ---------------------------------------------------------------------
# VOTAR
# ---------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
def votar():
    if request.method == "GET":
        return mostrar("votar.html", candidatos=candidatos_actuales())

    # si llega aqui es porque presionaron el boton de votar
    privada, publica = obtener_claves()
    dui = request.form.get("dui", "")
    candidato = request.form.get("candidato", "")

    if not candidato.isdigit():
        return mostrar("votar.html", candidatos=candidatos_actuales(),
                       error="Selecciona un candidato antes de votar.")

    ok, mensaje, pasos, entrada = urna.emitir_voto(dui, int(candidato), publica)

    if not ok:
        return mostrar("votar.html", candidatos=candidatos_actuales(), error=mensaje)

    # el voto se guardo bien, ahora muestro la confirmacion y su recorrido
    pagina = mostrar(
        "recorrido.html",
        entrada=entrada,
        hora=datetime.now().strftime("%d/%m/%Y %H:%M"),
        # ===== INICIO DEMOSTRACION: en una eleccion real se borra este bloque completo =====
        # los pasos del cifrado solo los usa el recorrido de recorrido.html.
        # La etapa 5 (descifrado) la pide la guia del proyecto: se abre el voto
        # con la clave privada para comprobar que es igual al original. En una
        # eleccion real la clave privada solo se usaria en el escrutinio
        pasos=pasos,
        entrada_json=json.dumps(entrada, indent=2),
        descifrado=cripto.descifrar_voto(entrada, privada),
        # ===== FIN DEMOSTRACION =====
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
    eleccion = urna.eleccion_actual()
    papeletas = []
    votantes = 0
    malas = None

    if eleccion["id"] is not None:
        papeletas = urna.leer_urna(eleccion["id"])
        votantes = base_datos.participacion(eleccion["id"])["participaron"]
        # si se presiono el boton de verificar, viene ?verificar=1 en la direccion
        if request.args.get("verificar"):
            malas = urna.verificar_integridad(eleccion["id"])

    return mostrar("urna.html", papeletas=papeletas, votantes=votantes, malas=malas)


# ---------------------------------------------------------------------
# ESCRUTINIO
# ---------------------------------------------------------------------
@app.route("/escrutinio")
def escrutinio():
    eleccion = urna.eleccion_actual()
    if eleccion["id"] is None or eleccion["estado"] == "Activo":
        return mostrar("escrutinio.html", resultado=None)

    privada, publica = obtener_claves()
    if cripto.huella_clave_publica(publica) != eleccion["huella_clave"]:
        return mostrar("escrutinio.html", resultado=None,
                       error="La clave del tribunal no es la misma con la que se cifró esta elección.")

    resultado = urna.escrutinio(eleccion["id"], privada)

    # porcentajes para dibujar las barras
    total = resultado["contados"]
    porcentajes = {}
    for candidato, votos in resultado["conteo"].items():
        if total > 0:
            porcentajes[candidato] = round(votos * 100 / total)
        else:
            porcentajes[candidato] = 0

    # el que tenga mas votos gana (si hay varios con lo mismo, es empate)
    mayor = max(resultado["conteo"].values(), default=0)
    ganadores = []
    for candidato, votos in resultado["conteo"].items():
        if votos == mayor and votos > 0:
            ganadores.append(candidato)

    cuadra = (resultado["registrados"] == resultado["contados"] == resultado["votantes"]
              and resultado["coinciden_capas"])

    return mostrar(
        "escrutinio.html",
        resultado=resultado,
        porcentajes=porcentajes,
        ganadores=ganadores,
        mayor=mayor,
        cuadra=cuadra,
        candidatos=list(resultado["conteo"].keys()),
    )


@app.route("/cerrar", methods=["POST"])
def cerrar():
    autorizado, mensaje = personal_autorizado(["administrador", "operador"])
    if not autorizado:
        return mostrar("escrutinio.html", resultado=None, error=mensaje)

    eleccion = urna.eleccion_actual()
    if eleccion["id"] is None:
        return mostrar("escrutinio.html", resultado=None, error="No hay ninguna elección.")

    ok, mensaje = base_datos.cerrar_eleccion(eleccion["id"])
    if not ok:
        return mostrar("escrutinio.html", resultado=None, error=mensaje)
    return redirect("/escrutinio")


# ---------------------------------------------------------------------
# ADMINISTRACION
# ---------------------------------------------------------------------

def leer_fecha(texto):
    # el campo datetime-local del navegador manda "2026-12-02T08:00"
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        return None


@app.route("/admin", methods=["GET", "POST"])
def admin():
    error = None
    aviso = None
    privada, publica = obtener_claves()
    eleccion = urna.eleccion_actual()

    if request.method == "POST":
        accion = request.form.get("accion")
        autorizado, error = personal_autorizado(["administrador", "operador"])

        if not autorizado:
            pass

        elif accion == "eleccion":
            inicio = leer_fecha(request.form.get("inicio", ""))
            cierre = leer_fecha(request.form.get("cierre", ""))
            nombre = request.form.get("nombre", "").strip()
            if eleccion["estado"] == "Activo":
                error = "Primero hay que finalizar la elección actual."
            elif nombre == "" or inicio is None or cierre is None:
                error = "Escribe el nombre y las dos fechas."
            elif cierre <= inicio:
                error = "La fecha de cierre tiene que ser después de la de inicio."
            else:
                ok, mensaje, _ = base_datos.crear_eleccion(
                    nombre, inicio, cierre, cripto.huella_clave_publica(publica))
                if ok:
                    aviso = "Se creó la elección. Ahora registra a los candidatos."
                else:
                    error = mensaje

        elif accion == "candidato":
            nombre = request.form.get("nombre", "").strip()
            cargo = request.form.get("cargo", "").strip()
            partido = request.form.get("partido", "").strip()
            fotografia = request.form.get("fotografia", "").strip() or None
            if eleccion["estado"] != "Activo":
                error = "No hay una elección activa."
            elif urna.total_votos(eleccion["id"]) > 0:
                error = "Ya hay votos en la urna. No se pueden agregar candidatos."
            elif nombre == "" or cargo == "" or partido == "":
                error = "Escribe el nombre, el cargo y el partido del candidato."
            else:
                try:
                    base_datos.registrar_candidato(eleccion["id"], nombre, cargo, partido, fotografia)
                    aviso = "Candidato registrado."
                except base_datos.pymysql.err.IntegrityError:
                    error = "Ese candidato ya está registrado en esta elección."

        elif accion == "votante":
            ok, mensaje = base_datos.registrar_votante(
                request.form.get("dui", "").strip(),
                request.form.get("nombre", "").strip(),
                request.form.get("apellido", "").strip(),
                request.form.get("carrera", "").strip(),
                request.form.get("correo", "").strip(),
            )
            if ok:
                aviso = mensaje
            else:
                error = mensaje

        else:
            error = "Acción desconocida."

        eleccion = urna.eleccion_actual()

    with open(cripto.RUTA_PUBLICA, "r") as f:
        clave_publica = f.read()

    candidatos = []
    participacion = None
    if eleccion["id"] is not None:
        candidatos = base_datos.leer_candidatos(eleccion["id"])
        participacion = base_datos.participacion(eleccion["id"])

    return mostrar("admin.html", clave_publica=clave_publica, candidatos=candidatos,
                   participacion=participacion, error=error, aviso=aviso)


if __name__ == "__main__":
    # el sitio de prueba usa otro puerto para no confundirlo con el real
    puerto = 8001 if base_datos.NOMBRE_BASE else 8000
    if base_datos.NOMBRE_BASE:
        print("SITIO DE PRUEBA, base de datos: " + base_datos.NOMBRE_BASE)
    print("Abre en el navegador:  http://127.0.0.1:" + str(puerto))
    app.run(port=puerto)
