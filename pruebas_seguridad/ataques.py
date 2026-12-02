# Ataques de la revision de seguridad contra la version con archivos JSON y
# sellos HMAC (commit 5f93628 de GitHub). Muestra que A1, A2 y A4 quedaron
# corregidos ahi, y que A3 seguia abierto: una papeleta duplicada o borrada
# no se detectaba. Con MySQL esos ataques los rechaza la base (ver pruebas.py,
# parte 3). Para correrlo hay que tener esa version en otra carpeta:
#   git worktree add ../voto-seguro-json 5f93628
#   .venv/bin/python -I pruebas_seguridad/ataques.py ../voto-seguro-json /tmp/datos_ataque
import os, sys, json, shutil, secrets, threading
R, D = sys.argv[1], sys.argv[2]; sys.path.insert(0, R)
import cripto, urna
shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
urna.CARPETA_DATOS = D
for n in ("VOTANTES", "URNA", "ELECCION"): setattr(urna, "RUTA_" + n, os.path.join(D, n.lower() + ".json"))
cripto.CARPETA_CLAVES = D; cripto.RUTA_SECRETO = os.path.join(D, "secreto.key")
priv, pub = cripto.generar_claves(); urna.iniciar_eleccion()
duis = [("52601815-7","Pablo Palacios"),("90830166-1","Walter Flores"),("13186091-3","Derian Reyes"),("39099603-2","Salvador Ardón")]
for d, c in duis: urna.emitir_voto(d, c, pub)
U, V = urna.leer_urna(), urna.leer_json(urna.RUTA_VOTANTES, [])
orden = [cripto.calcular_sello(urna.limpiar_dui(d)) for d,_ in duis]
print("A1 votantes en orden de llegada:", V == orden, "| ordenados:", V == sorted(V))
print("A2 SHA-256 simple del DUI aparece:", cripto.calcular_hash("526018157") in V)
# A3-bis: duplicar una papeleta valida + agregar votante falso
U.append(dict(U[0])); urna.escribir_json(urna.RUTA_URNA, U)
V.append(secrets.token_hex(32)); V.sort(); urna.escribir_json(urna.RUTA_VOTANTES, V)
urna.cerrar_eleccion(); r = urna.escrutinio(priv)
print("A3 papeleta DUPLICADA: integridad malas =", urna.verificar_integridad(), "| conteo =", r["conteo"], "| reg/cont/vot =", r["registrados"], r["contados"], r["votantes"], "| errores =", r["errores"])
# A3-ter: borrar una papeleta y un votante
urna.iniciar_eleccion()
for d, c in duis: urna.emitir_voto(d, c, pub)
U, V = urna.leer_urna(), urna.leer_json(urna.RUTA_VOTANTES, [])
borrada = U.pop(0); V.pop(0); urna.escribir_json(urna.RUTA_URNA, U); urna.escribir_json(urna.RUTA_VOTANTES, V)
urna.cerrar_eleccion(); r = urna.escrutinio(priv)
print("A3 papeleta BORRADA: integridad malas =", urna.verificar_integridad(), "| reg/cont/vot =", r["registrados"], r["contados"], r["votantes"], "| errores =", r["errores"])
# A4
urna.iniciar_eleccion(); b = threading.Barrier(20); ok = []; err = []
def f():
    b.wait()
    try: ok.append(urna.emitir_voto("78657975-9", "Pablo Palacios", pub)[0])
    except Exception as e: err.append(repr(e))
ts = [threading.Thread(target=f) for _ in range(20)]; [t.start() for t in ts]; [t.join() for t in ts]
print("A4 20 envíos simultáneos: aceptados", sum(ok), "| errores", len(err), "| urna", urna.total_votos(), "| votantes", urna.total_votantes())
