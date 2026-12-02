# Carga los datos iniciales en la base de datos. Se corre una vez:
#   python cargar_datos.py
#
# 1. Crea el primer usuario del tribunal (rol administrador). Pide el
#    usuario y la contraseña en la terminal; la contraseña no se muestra.
# 2. Crea una eleccion de demostracion con los 4 candidatos, abierta
#    desde ahora y por 12 horas.
# 3. Registra como votantes los 9 DUI de prueba del README.
#
# Si algo ya existe (el usuario, una eleccion activa, un votante), lo salta.

import getpass
from datetime import datetime, timedelta

import cripto
import base_datos


CANDIDATOS = [
    ("Pablo Palacios", "Lista 1"),
    ("Salvador Ardón", "Lista 2"),
    ("Walter Flores", "Lista 3"),
    ("Derian Reyes", "Lista 4"),
]
CARGO = "Representante estudiantil"

DUI_DE_PRUEBA = [
    "52601815-7", "90830166-1", "13186091-3", "39099603-2", "08246281-4",
    "94821993-5", "51819093-7", "78657975-9", "78778932-3",
]


def crear_usuario():
    print("1. Usuario del tribunal")
    usuario = input("   Usuario: ").strip()
    if base_datos.leer_usuario(usuario) is not None:
        print("   Ese usuario ya existe, no se cambia.")
        return

    nombre = input("   Nombre completo: ").strip()
    contrasena = getpass.getpass("   Contraseña (mínimo 12 caracteres): ")
    while len(contrasena) < 12 or contrasena != getpass.getpass("   Repite la contraseña: "):
        print("   Las contraseñas no coinciden o son muy cortas. Intenta otra vez.")
        contrasena = getpass.getpass("   Contraseña (mínimo 12 caracteres): ")

    sal, hash_contrasena = cripto.proteger_contrasena(contrasena)
    base_datos.registrar_usuario(usuario, nombre, "administrador", sal, hash_contrasena)
    print("   Usuario creado con el rol administrador.")


def crear_eleccion():
    print("2. Elección de demostración")
    actual = base_datos.eleccion_actual()
    if actual is not None and actual["estado"] == "Activo":
        print("   Ya hay una elección activa (" + actual["nombre"] + "), no se crea otra.")
        return

    # la huella dice con que clave RSA se cifraran los votos
    privada, publica = cripto.cargar_claves()
    if privada is None:
        privada, publica = cripto.generar_claves()
        cripto.guardar_claves(privada, publica)

    inicio = datetime.now().replace(second=0, microsecond=0)
    cierre = inicio + timedelta(hours=12)
    nombre = "Elección estudiantil " + inicio.strftime("%Y-%m-%d %H:%M")
    ok, mensaje, id_eleccion = base_datos.crear_eleccion(
        nombre, inicio, cierre, cripto.huella_clave_publica(publica))
    if not ok:
        print("   " + mensaje)
        return

    for candidato, partido in CANDIDATOS:
        base_datos.registrar_candidato(id_eleccion, candidato, CARGO, partido)
    print("   " + nombre + ", abierta hasta " + cierre.strftime("%d/%m/%Y %H:%M"))
    print("   Candidatos: " + ", ".join(c for c, _ in CANDIDATOS))


def registrar_votantes():
    print("3. Votantes de prueba")
    registrados = 0
    numero = 0
    for dui in DUI_DE_PRUEBA:
        numero += 1
        ok, _ = base_datos.registrar_votante(
            dui, "Estudiante", "De Prueba " + str(numero), "Ingeniería en Sistemas",
            "estudiante" + str(numero) + "@ejemplo.com")
        if ok:
            registrados += 1
    print("   Nuevos: " + str(registrados) + " (los demás ya estaban registrados)")


if __name__ == "__main__":
    crear_usuario()
    crear_eleccion()
    registrar_votantes()
    print()
    print("Listo. Abre la aplicación con:  python app.py")
