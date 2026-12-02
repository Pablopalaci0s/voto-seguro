# Prueba de la aplicacion web completa con el cliente de pruebas de Flask, sobre
# la base sistema_votacion_prueba: crear eleccion, candidatos y votantes, votar,
# verificar la urna, cerrar con usuario del tribunal y hacer el escrutinio.
# Usa claves RSA temporales en la carpeta que se le da:
#   .venv/bin/python -I pruebas_seguridad/probar_web.py . /tmp/claves_web
import os, sys, re, secrets, shutil
from datetime import datetime, timedelta
P, D = sys.argv[1], sys.argv[2]; sys.path.insert(0, P); os.chdir(P)
import cripto, base_datos
shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
base_datos.NOMBRE_BASE = "sistema_votacion_prueba"
cripto.CARPETA_CLAVES = D
cripto.RUTA_PRIVADA = os.path.join(D, "privada.pem"); cripto.RUTA_PUBLICA = os.path.join(D, "publica.pem"); cripto.RUTA_SECRETO = os.path.join(D, "secreto.key")
import app as aplicacion
c = aplicacion.app.test_client()
res = []
def ok(n, cond): res.append(bool(cond)); print(("  OK    " if cond else "  FALLO ") + n)
def texto(r): return r.get_data(as_text=True)
def avisos(r): return re.findall(r'class="aviso (?:ok|error)">([^<]*)<', texto(r))

u_admin, u_aud = "adm_" + secrets.token_hex(3), "aud_" + secrets.token_hex(3)
clave = "contraseña-de-prueba-123"
for u, rol in ((u_admin, "administrador"), (u_aud, "auditor")):
    sal, h = cripto.proteger_contrasena(clave); base_datos.registrar_usuario(u, "Prueba", rol, sal, h)
cred = {"usuario": u_admin, "clave": clave}

# esta prueba crea su propia eleccion desde la web, y la web no deja crear
# otra mientras haya una activa. No cierro la que haya: puede ser la del sitio de prueba
act = base_datos.eleccion_actual()
if act and act["estado"] == "Activo":
    print("Hay una elección activa en " + base_datos.NOMBRE_BASE + " (" + act["nombre"] + ").")
    print("Ciérrala desde Escrutinio en el sitio de prueba y vuelve a correr esta prueba.")
    sys.exit(1)

for ruta in ("/", "/urna", "/escrutinio", "/admin"):
    ok("GET %s responde 200" % ruta, c.get(ruta).status_code == 200)

ahora = datetime.now()
f = lambda d: d.strftime("%Y-%m-%dT%H:%M")
n_acceso = lambda: base_datos.consultar("SELECT COUNT(*) n FROM auditoria WHERE accion = 'Acceso rechazado al tribunal'")[0]["n"]
antes = n_acceso()
r = c.post("/admin", data=dict(cred, clave="mala", accion="eleccion", nombre="x", inicio=f(ahora), cierre=f(ahora)))
ok("contraseña mala rechazada", avisos(r) == ["Usuario o contraseña incorrectos."])
ok("el acceso rechazado quedó en la auditoría", n_acceso() == antes + 1)
ok("la auditoría no guarda la contraseña", "mala" not in str(base_datos.consultar("SELECT detalle FROM auditoria ORDER BY id_auditoria DESC LIMIT 1")))
r = c.post("/admin", data={"usuario": u_aud, "clave": clave, "accion": "eleccion", "nombre": "x", "inicio": f(ahora), "cierre": f(ahora + timedelta(hours=1))})
ok("auditor no puede crear elecciones", any("auditor" in a for a in avisos(r)))
r = c.post("/admin", data=dict(cred, accion="eleccion", nombre="Web " + secrets.token_hex(3), inicio=f(ahora - timedelta(minutes=1)), cierre=f(ahora + timedelta(hours=1))))
ok("se crea la elección desde la web", "Se creó la elección" in texto(r))
for n in ("Pablo Palacios", "Salvador Ardón", "Walter Flores", "Derian Reyes"):
    r = c.post("/admin", data=dict(cred, accion="candidato", nombre=n, cargo="Representante estudiantil", partido="Lista", fotografia=""))
ok("4 candidatos registrados desde la web", "Candidato registrado" in texto(r) and texto(r).count("Representante estudiantil") >= 4)
dui = None
while True:
    b = "%08d" % secrets.randbelow(10**8); s = sum(int(x)*(9-i) for i, x in enumerate(b)); dui = b + "-" + str((10 - s % 10) % 10)
    r = c.post("/admin", data=dict(cred, accion="votante", dui=dui, nombre="Ana", apellido="López", carrera="Sistemas", correo="ana@ejemplo.com"))
    if "Votante registrado" in texto(r): break
ok("votante registrado desde la web", True)

pag = texto(c.get("/"))
ids = re.findall(r'name="candidato" value="(\d+)"', pag)
ok("la página de votar muestra 4 candidatos con partido y cargo", len(ids) == 4 and "Lista · Representante estudiantil" in pag)
r = c.post("/", data={"dui": dui, "candidato": ids[1]})
t = texto(r)
ok("se emite el voto y se muestra la confirmación", "Voto enviado" in t)
ok("Cache-Control: no-store en la confirmación", r.headers.get("Cache-Control") == "no-store")
# A7: al votar, el unico descifrado tiene que estar dentro de un bloque
# DEMOSTRACION de app.py. Asi, al borrar esos bloques para una eleccion real,
# la clave privada solo se usa en el escrutinio. Se revisa el codigo, porque
# mientras exista el recorrido la pagina siempre muestra el voto descifrado
dentro, fuera = False, []
for numero, linea in enumerate(open(os.path.join(P, "app.py"), encoding="utf-8"), 1):
    if "INICIO DEMOSTRACION" in linea: dentro = True
    if "descifrar_voto" in linea and not dentro: fuera.append(numero)
    if "FIN DEMOSTRACION" in linea: dentro = False
ok("A7: en app.py, descifrar_voto solo está dentro de bloques DEMOSTRACION", fuera == [])
# ===== INICIO DEMOSTRACION: en una eleccion real se borra este bloque completo =====
ok("el recorrido muestra las 6 etapas que pide la guía",
   all(x in t for x in ("Voto original", "Cifrado", "Voto cifrado", "Urna electrónica", "Descifrado", "Escrutinio")))
ok("el recorrido comprueba que el descifrado es igual al original", "✓ Es igual al voto original (Salvador Ardón)" in t)
# ===== FIN DEMOSTRACION =====
r = c.post("/", data={"dui": dui, "candidato": ids[0]})
ok("segundo voto rechazado en la web", "ya votó" in texto(r))
r = c.post("/", data={"dui": "52601815-3", "candidato": ids[0]})
ok("DUI inválido rechazado en la web", "no es válido" in texto(r))
r = c.post("/admin", data=dict(cred, accion="candidato", nombre="Tarde", cargo="x", partido="x"))
ok("no se agregan candidatos con votos en urna", "Ya hay votos" in texto(r))
t = texto(c.get("/urna?verificar=1"))
ok("la urna muestra 1 papeleta íntegra", "Todas las papeletas están intactas" in t and ">1</span>" in t)
ok("el encabezado dice 1 voto en urna", "1 voto en urna" in t)

r = c.post("/cerrar", data={"usuario": u_admin, "clave": "mala"})
ok("cerrar con contraseña mala es rechazado", "Usuario o contraseña incorrectos" in texto(r))
r = c.post("/cerrar", data={"usuario": u_aud, "clave": clave})
ok("el auditor no puede cerrar", "auditor" in texto(r))
r = c.post("/cerrar", data=cred)
ok("el administrador cierra la elección", r.status_code == 302)
t = texto(c.get("/escrutinio"))
ok("escrutinio: ganador Salvador Ardón", "Ganador" in t and "Salvador Ardón" in t)
ok("escrutinio: cuadra y las dos capas coinciden", "✓ Los votos registrados coinciden" in t and "✓ El conteo de la aplicación" in t)
ok("la página de votar dice que terminó", "La votación ya terminó" in texto(c.get("/")))
print(f"\n{sum(res)} de {len(res)}")
