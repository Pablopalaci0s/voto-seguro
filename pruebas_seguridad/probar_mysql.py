# Pruebas de la base de datos MySQL contra sistema_votacion_prueba.
# Necesita la base instalada (ver el documento de comandos) y datos/bd.ini y datos/bd_admin.ini:
#   .venv/bin/python -I pruebas_seguridad/probar_mysql.py .
# Pruebas de sistema_votacion contra la base sistema_votacion_prueba.
import sys, os, re, secrets, threading, configparser
from datetime import datetime, timedelta
P = sys.argv[1]; sys.path.insert(0, P)
import pymysql, base_datos as bd
BASE = "sistema_votacion_prueba"
original = bd.leer_config
def cfg():
    c = original(); c["base"] = BASE; return c
bd.leer_config = cfg

def conectar_como(usuario, clave):
    return pymysql.connect(host="localhost", user=usuario, password=clave, database=BASE,
                           cursorclass=pymysql.cursors.DictCursor, autocommit=True, charset="utf8mb4")
adm = configparser.ConfigParser(); adm.read(os.path.join(P, "datos", "bd_admin.ini"))
ADMIN = (adm["mysql"]["usuario"], adm["mysql"]["contrasena"])
AUDITOR = ("auditor", "Auditor2027!")

res = []
def dui_nuevo():
    # un DUI valido al azar, que casi seguro no esta registrado
    base = "%08d" % secrets.randbelow(10 ** 8)
    suma = sum(int(d) * (9 - i) for i, d in enumerate(base))
    return base + "-" + str((10 - suma % 10) % 10)
def ok(nombre, cond): res.append(bool(cond)); print(("  OK    " if cond else "  FALLO ") + nombre)
def falla(usuario_clave, sql, args=()):
    c = conectar_como(*usuario_clave)
    try:
        with c.cursor() as cur: cur.execute(sql, args)
        return None
    except pymysql.err.MySQLError as e:
        return e.args
    finally: c.close()
def papeleta():
    return {"papeleta": secrets.token_hex(16), "nonce": "bm9uY2U=", "voto_cifrado": "Y2lmcmFkbw==",
            "clave_envuelta": "Y2xhdmU=", "hash": "0"*64, "firma": "ZmlybWE="}
def auditoria(accion):
    return bd.consultar("SELECT COUNT(*) n FROM auditoria WHERE accion = %s", (accion,))[0]["n"]

print("Modulo 3: proceso electoral")
ahora = datetime.now()
nombre = "Prueba " + secrets.token_hex(3)
listo, _, ide = bd.crear_eleccion(nombre, ahora - timedelta(minutes=1), ahora + timedelta(hours=2), "abcd1234abcd1234")
ok("se crea la elección", listo and ide)
ok("fecha de cierre antes del inicio es rechazada",
   falla(ADMIN, "INSERT INTO elecciones (nombre, fecha_inicio, fecha_cierre, huella_clave) VALUES ('x', NOW(), NOW() - INTERVAL 1 DAY, 'abcd1234abcd1234')") is not None)

print("Modulo 2: candidatos")
cands = [bd.registrar_candidato(ide, n, "Presidente estudiantil", p, "static/fotos/%d.png" % i)
         for i, (n, p) in enumerate([("Pablo Palacios", "Movimiento A"), ("Salvador Ardón", "Movimiento B"),
                                     ("Walter Flores", "Movimiento C"), ("Derian Reyes", "Movimiento D")])]
ok("4 candidatos con cargo, partido y foto", len(bd.leer_candidatos(ide)) == 4)

print("Modulo 1: votantes")
duis = ["52601815-7","90830166-1","13186091-3","39099603-2","08246281-4","94821993-5","51819093-7","78657975-9","78778932-3"]
for i, d in enumerate(duis):
    r = bd.registrar_votante(d, "Nombre%d" % i, "Apellido%d" % i, "Ingeniería en Sistemas", "est%d@esintec.edu.sv" % i)
    if not r[0] and "ya está registrado" not in (r[1] or ""): print("   ", r)
ok("DUI con dígito verificador malo es rechazado", bd.registrar_votante("52601815-8", "a", "b", "c", "a@b.co")[0] is False)
ok("DUI repetido (sin guion) es rechazado", bd.registrar_votante("526018157", "a", "b", "c", "a@b.co")[0] is False)
ok("correo inválido es rechazado", bd.registrar_votante(dui_nuevo(), "a", "b", "c", "no-es-correo")[0] is False)
ok("trigger: inserción de votantes auditada", auditoria("Inserción de votante") >= 9)

print("Cifrado")
fila = bd.consultar("SELECT dui_cifrado, correo_cifrado FROM votantes LIMIT 1")[0]
# el cifrado es al azar y a veces trae los bytes de "@" o "-", asi que se
# revisa que no se vea el texto: que no tenga 8 digitos seguidos ni un correo
ok("DUI y correo aparecen cifrados en la tabla",
   not re.search(rb"[0-9]{8}", fila["dui_cifrado"]) and not re.search(rb"[a-z]+@[a-z]+\.", fila["correo_cifrado"]))
ok("operador NO puede leer las claves", falla(("operador", original()["contrasena"]), "SELECT * FROM votacion_claves_prueba.claves") is not None)
ok("auditor NO puede leer las claves", falla(AUDITOR, "SELECT * FROM votacion_claves_prueba.claves") is not None)
ok("admin NO puede leer las claves", falla(ADMIN, "SELECT * FROM votacion_claves_prueba.claves") is not None)
ok("operador NO puede ver votantes descifrados", falla(("operador", original()["contrasena"]), "CALL sp_ver_votantes()") is not None)
ok("auditor NO puede ver votantes descifrados", falla(AUDITOR, "CALL sp_ver_votantes()") is not None)
c = conectar_como(*ADMIN)
with c.cursor() as cur: cur.execute("CALL sp_ver_votantes()"); vis = cur.fetchall()
c.close()
ok("admin SÍ ve DUI y correo descifrados", any(v["dui"] == "52601815-7" for v in vis) and any("@" in v["correo"] for v in vis))

print("Modulo 4: emisión de voto")
elegidos = [0, 1, 2, 0, 3, 0, 1, 2, 0]   # Pablo 4, Salvador 2, Walter 2, Derian 1
for d, k in zip(duis, elegidos):
    r = bd.emitir_voto(d, ide, cands[k], papeleta())
    if not r[0]: print("   ", r)
ok("9 votos emitidos", bd.participacion(ide)["votos_en_urna"] == 9)
ok("DUI no registrado no puede votar", bd.emitir_voto(dui_nuevo(), ide, cands[0], papeleta()) == (False, "Este DUI no está registrado como votante."))
ok("candidato de otra elección rechazado", bd.emitir_voto(duis[0], ide, 999999, papeleta())[0] is False)
ok("voto duplicado rechazado", bd.emitir_voto(duis[0], ide, cands[1], papeleta()) == (False, "Este DUI ya votó. No se puede votar dos veces."))
v = bd.consultar("SELECT voto_bd FROM votos WHERE id_eleccion = %s", (ide,))
ok("capa 2: ningún voto cifrado se repite aunque sea el mismo candidato", len({x["voto_bd"] for x in v}) == 9)
ok("trigger: emisión de votos auditada", auditoria("Emisión de voto") >= 9)

b = threading.Barrier(20); salidas = []; errores = []
bd.registrar_votante("78778932-3", "x", "y", "z", "z@z.co")
nuevo = "99999999-9"
# buscar un DUI valido que no este registrado
import urna
for n in range(10000000, 10001000):
    cand = "%08d" % n
    for dv in range(10):
        if urna.dui_valido(cand + str(dv)): nuevo = cand + "-" + str(dv); break
    if bd.registrar_votante(nuevo, "Hilo", "Prueba", "x", "h@h.co")[0]: break
def f():
    b.wait()
    try: salidas.append(bd.emitir_voto(nuevo, ide, cands[3], papeleta())[0])
    except Exception as ex: errores.append(repr(ex))
ts = [threading.Thread(target=f) for _ in range(20)]; [t.start() for t in ts]; [t.join() for t in ts]
print(f"        20 envíos simultáneos: aceptados {sum(salidas)}, rechazados {salidas.count(False)}, errores {len(errores)} {errores[:1]}")
ok("con 20 envíos simultáneos del mismo DUI solo entra 1", sum(salidas) == 1 and not errores)

print("Impedir modificación y eliminación")
OP = ("operador", original()["contrasena"])
def votos_de(ide):
    return bd.consultar("SELECT id_voto, firma FROM votos WHERE id_eleccion = %s ORDER BY id_voto", (ide,))
# el trigger no da error en un UPDATE: anota el intento y deja el voto como estaba
antes = votos_de(ide)
intentos = auditoria("Intento de modificación de voto")
ok("el UPDATE del operador no da error", falla(OP, "UPDATE votos SET firma = 'x' WHERE id_eleccion = %s", (ide,)) is None)
ok("pero los votos siguen iguales", votos_de(ide) == antes)
ok("y el intento de modificación quedó auditado", auditoria("Intento de modificación de voto") == intentos + len(antes))
p_antes = bd.consultar("SELECT * FROM participaciones WHERE id_eleccion = %s ORDER BY id_votante", (ide,))
intentos = auditoria("Intento de modificación de participación")
falla(ADMIN, "UPDATE participaciones SET id_eleccion = 1 WHERE id_eleccion = %s", (ide,))
ok("una participación tampoco cambia y el intento queda auditado",
   bd.consultar("SELECT * FROM participaciones WHERE id_eleccion = %s ORDER BY id_votante", (ide,)) == p_antes
   and auditoria("Intento de modificación de participación") == intentos + len(p_antes))
ok("operador NO puede eliminar (no tiene DELETE)", falla(OP, "DELETE FROM votos WHERE id_eleccion = %s", (ide,)) is not None)
ok("admin tampoco puede eliminar un voto", falla(ADMIN, "DELETE FROM votos WHERE id_eleccion = %s", (ide,)) is not None)
ok("no se borro ningun voto", votos_de(ide) == antes)
ok("admin NO puede borrar una participación para votar de nuevo", falla(ADMIN, "DELETE FROM participaciones WHERE id_eleccion = %s", (ide,)) is not None)
ok("NO se puede meter un voto directo en la tabla", falla(OP,
   "INSERT INTO votos VALUES (%s, %s, 'n', 'c', 'k', 'x', %s, 'f')", (secrets.token_hex(16), ide, "0"*64)) is not None)
ok("admin NO puede borrar la auditoría", falla(ADMIN, "DELETE FROM auditoria") is not None)
ok("auditor NO puede insertar (solo lectura)", falla(AUDITOR, "INSERT INTO usuarios (usuario, nombre_completo, rol, sal, hash_contrasena) VALUES ('x','x','auditor','x','x')") is not None)

print("Candidatos")
c = conectar_como(*OP)
with c.cursor() as cur: cur.execute("UPDATE candidatos SET partido = 'Movimiento D2' WHERE id_candidato = %s", (cands[3],))
c.close()
ok("trigger: actualización de candidato auditada", auditoria("Actualización de candidato") >= 1)

print("Cierre y resultados")
ok("antes de cerrar, v_resultados no muestra nada", bd.resultados(ide) == [])
ok("se cierra la elección", bd.cerrar_eleccion(ide)[0])
ok("después de cerrar no se puede votar", bd.emitir_voto(duis[0], ide, cands[0], papeleta())[0] is False)
intentos = auditoria("Intento de modificar elección finalizada")
falla(ADMIN, "UPDATE elecciones SET estado = 'Activo' WHERE id_eleccion = %s", (ide,))
ok("no se puede reabrir la elección", bd.leer_eleccion(ide)["estado"] == "Finalizado")
ok("y el intento de reabrirla quedó auditado", auditoria("Intento de modificar elección finalizada") == intentos + 1)
r = {x["candidato"]: x["votos"] for x in bd.resultados(ide)}
print("       ", r)
ok("conteo correcto (Pablo 4, Salvador 2, Walter 2, Derian 2)", r == {"Pablo Palacios": 4, "Salvador Ardón": 2, "Walter Flores": 2, "Derian Reyes": 2})
ok("el auditor puede ver resultados agregados", falla(AUDITOR, "SELECT * FROM v_resultados") is None)
p = bd.participacion(ide)
ok("participación cuadra con votos en urna", p["cuadra"] == 1 and p["participaron"] == 10)
ok("auditoría registra el usuario que se conectó (no root)",
   bd.consultar("SELECT COUNT(*) n FROM auditoria WHERE usuario LIKE 'operador@%%'")[0]["n"] > 0)
print(f"\n{sum(res)} de {len(res)}")
