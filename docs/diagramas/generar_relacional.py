# Genera el modelo relacional de sistema_votacion en SVG.
# Uso: python3 docs/diagramas/generar_relacional.py docs/diagramas/modelo_relacional.svg
#      magick -density 192 -background white docs/diagramas/modelo_relacional.svg -flatten docs/diagramas/modelo_relacional.png
import sys

FUENTE = "Noto Sans, Liberation Sans, sans-serif"
MONO = "Noto Sans Mono, Liberation Mono, monospace"
ANCHO_T, CAB, FILA = 340, 42, 27

# columna: (marca, nombre, tipo, cifrada)
TABLAS = {
    "votantes": (40, 130, [
        ("PK", "id_votante", "INT UNSIGNED", False),
        ("UQ", "huella_dui", "CHAR(64)", False),
        ("", "dui_cifrado", "VARBINARY(64)", True),
        ("", "nombre", "VARCHAR(60)", False),
        ("", "apellido", "VARCHAR(60)", False),
        ("", "carrera", "VARCHAR(100)", False),
        ("", "correo_cifrado", "VARBINARY(320)", True),
        ("", "fecha_registro", "DATETIME", False),
    ]),
    "participaciones": (450, 190, [
        ("PK FK", "id_votante", "INT UNSIGNED", False),
        ("PK FK", "id_eleccion", "INT UNSIGNED", False),
    ]),
    "elecciones": (860, 130, [
        ("PK", "id_eleccion", "INT UNSIGNED", False),
        ("UQ", "nombre", "VARCHAR(100)", False),
        ("", "fecha_inicio", "DATETIME", False),
        ("", "fecha_cierre", "DATETIME", False),
        ("", "estado", "ENUM('Activo','Finalizado')", False),
        ("", "huella_clave", "CHAR(16)", False),
    ]),
    "candidatos": (1290, 130, [
        ("PK", "id_candidato", "INT UNSIGNED", False),
        ("FK", "id_eleccion", "INT UNSIGNED", False),
        ("", "nombre", "VARCHAR(100)", False),
        ("", "cargo", "VARCHAR(100)", False),
        ("", "partido", "VARCHAR(100)", False),
        ("", "fotografia", "VARCHAR(255)", False),
    ]),
    "votos": (860, 470, [
        ("PK", "id_voto", "CHAR(32)", False),
        ("FK", "id_eleccion", "INT UNSIGNED", False),
        ("", "nonce", "VARCHAR(32)", False),
        ("", "voto_cifrado", "VARCHAR(1024)", True),
        ("", "clave_envuelta", "VARCHAR(1024)", True),
        ("", "voto_bd", "VARBINARY(64)", True),
        ("", "hash", "CHAR(64)", False),
        ("", "firma", "VARCHAR(256)", False),
    ]),
    "usuarios": (40, 470, [
        ("PK", "id_usuario", "INT UNSIGNED", False),
        ("UQ", "usuario", "VARCHAR(50)", False),
        ("", "nombre_completo", "VARCHAR(120)", False),
        ("", "rol", "ENUM(3 roles)", False),
        ("", "sal", "CHAR(32)", False),
        ("", "hash_contrasena", "CHAR(128)", False),
        ("", "activo", "BOOLEAN", False),
        ("", "fecha_creacion", "DATETIME", False),
    ]),
    "auditoria": (450, 470, [
        ("PK", "id_auditoria", "INT UNSIGNED", False),
        ("", "usuario", "VARCHAR(100)", False),
        ("", "accion", "VARCHAR(100)", False),
        ("", "tabla", "VARCHAR(50)", False),
        ("", "detalle", "VARCHAR(255)", False),
        ("", "fecha", "DATETIME", False),
    ]),
    "claves": (1290, 650, [
        ("PK", "nombre", "VARCHAR(20)", False),
        ("", "valor", "VARBINARY(32)", True),
    ]),
}

AZUL, AZUL_CLARO, GRIS, TINTA, SUAVE = "#1A3A6E", "#E6ECF5", "#94A3B8", "#0F172A", "#64748B"
DORADO, VERDE, ROJO, MORADO = "#B7791F", "#0F766E", "#B91C1C", "#6D28D9"
COLOR_MARCA = {"PK": DORADO, "FK": VERDE, "UQ": MORADO}

def y_fila(tabla, i):
    return TABLAS[tabla][1] + CAB + i * FILA + FILA / 2

def alto(tabla):
    return CAB + len(TABLAS[tabla][2]) * FILA

partes = []
def agregar(s): partes.append(s)

def dibujar_tabla(nombre, titulo=None, punteada=False):
    x, y, cols = TABLAS[nombre]
    h = alto(nombre)
    borde = 'stroke-dasharray="6 4"' if punteada else ""
    agregar(f'<rect x="{x}" y="{y}" width="{ANCHO_T}" height="{h}" rx="8" fill="white" stroke="{AZUL}" stroke-width="1.5" {borde}/>')
    agregar(f'<path d="M{x} {y+8} a8 8 0 0 1 8 -8 h{ANCHO_T-16} a8 8 0 0 1 8 8 v{CAB-8} h-{ANCHO_T} z" fill="{AZUL}"/>')
    agregar(f'<text x="{x+16}" y="{y+27}" font-size="17" font-weight="700" fill="white">{titulo or nombre}</text>')
    for i, (marca, col, tipo, cifrada) in enumerate(cols):
        yy = y + CAB + i * FILA
        if i % 2 == 1:
            agregar(f'<rect x="{x+1}" y="{yy}" width="{ANCHO_T-2}" height="{FILA}" fill="#F8FAFC"/>')
        mx = x + 12
        for m in marca.split():
            agregar(f'<rect x="{mx}" y="{yy+6}" width="26" height="15" rx="3" fill="{COLOR_MARCA[m]}"/>')
            agregar(f'<text x="{mx+13}" y="{yy+17.5}" font-size="10" font-weight="700" fill="white" text-anchor="middle">{m}</text>')
            mx += 30
        peso = "700" if "PK" in marca else "400"
        color_col = ROJO if cifrada else TINTA
        agregar(f'<text x="{x+76}" y="{yy+18.5}" font-size="13.5" font-weight="{peso}" fill="{color_col}">{col}</text>')
        tipo_txt = tipo.replace("'", "&apos;")
        agregar(f'<text x="{x+ANCHO_T-12}" y="{yy+18.5}" font-size="11.5" fill="{SUAVE}" text-anchor="end" font-family="{MONO}">{tipo_txt}</text>')
        if cifrada:
            agregar(f'<rect x="{x+12}" y="{yy+5}" width="54" height="17" rx="8" fill="#FEE2E2" stroke="{ROJO}" stroke-width="1"/>')
            agregar(f'<text x="{x+39}" y="{yy+17}" font-size="10" font-weight="700" fill="{ROJO}" text-anchor="middle">cifrado</text>')

# relacion 1 a N: linea con la marca "uno" al inicio y la pata de gallo al final
def relacion(d, etiqueta=None, ex=0, ey=0, punteada=False):
    estilo = f'stroke="{AZUL}" stroke-width="1.8" fill="none"'
    if punteada:
        agregar(f'<path d="{d}" stroke="{ROJO}" stroke-width="1.8" fill="none" stroke-dasharray="7 5"/>')
    else:
        agregar(f'<path d="{d}" {estilo} marker-start="url(#uno)" marker-end="url(#muchos)"/>')
    if etiqueta:
        for i, linea in enumerate(etiqueta.split("|")):
            agregar(f'<text x="{ex}" y="{ey + i*17}" font-size="12.5" fill="{ROJO if punteada else SUAVE}" font-style="italic">{linea}</text>')

ANCHO, ALTO = 1760, 900
agregar(f'<svg xmlns="http://www.w3.org/2000/svg" width="{ANCHO}" height="{ALTO}" viewBox="0 0 {ANCHO} {ALTO}" font-family="{FUENTE}">')
agregar(f'''<defs>
  <marker id="muchos" viewBox="0 0 22 22" refX="22" refY="11" markerWidth="22" markerHeight="22" markerUnits="userSpaceOnUse" orient="auto">
    <path d="M22 1 L6 11 L22 21 M6 11 L22 11 M3 3 L3 19" stroke="{AZUL}" stroke-width="1.8" fill="none"/>
  </marker>
  <marker id="uno" viewBox="0 0 22 22" refX="22" refY="11" markerWidth="22" markerHeight="22" markerUnits="userSpaceOnUse" orient="auto-start-reverse">
    <path d="M10 3 L10 19 M15 3 L15 19" stroke="{AZUL}" stroke-width="1.8" fill="none"/>
  </marker>
</defs>''')
agregar(f'<rect width="{ANCHO}" height="{ALTO}" fill="white"/>')
agregar(f'<text x="40" y="52" font-size="26" font-weight="700" fill="{AZUL}">Modelo relacional: base de datos sistema_votacion</text>')
agregar(f'<text x="40" y="84" font-size="15" fill="{SUAVE}">7 tablas y 4 llaves foráneas. Ninguna relación une al votante con su voto: participaciones dice quién votó y votos guarda el voto cifrado.</text>')

# --- relaciones (antes que las tablas, para que las tablas queden encima) ---
x_vt, x_pa, x_el, x_ca = (TABLAS[t][0] for t in ("votantes", "participaciones", "elecciones", "candidatos"))
# votantes 1 - N participaciones
y1, y2 = y_fila("votantes", 0), y_fila("participaciones", 0)
relacion(f"M{x_vt+ANCHO_T} {y1} H{x_vt+ANCHO_T+40} V{y2} H{x_pa}")
# elecciones 1 - N participaciones
y1, y2 = y_fila("elecciones", 0), y_fila("participaciones", 1)
relacion(f"M{x_el} {y1} H{x_el-40} V{y2} H{x_pa+ANCHO_T}")
# elecciones 1 - N candidatos
y1, y2 = y_fila("candidatos", 1), y_fila("elecciones", 0)
relacion(f"M{x_el+ANCHO_T} {y2} H{x_el+ANCHO_T+50} V{y1} H{x_ca}")
# elecciones 1 - N votos (de abajo de elecciones a arriba de votos)
xm = x_el + 170
relacion(f"M{xm} {TABLAS['elecciones'][1]+alto('elecciones')} V{TABLAS['votos'][1]}")
# votos ... candidatos: no hay llave, el candidato va cifrado dentro del voto
yv = y_fila("votos", 5)
x_paso = x_el + ANCHO_T + 45          # entre votos y la tabla claves
y_abajo = TABLAS['candidatos'][1] + alto('candidatos')
relacion(f"M{x_el+ANCHO_T} {yv} H{x_paso} V{y_abajo + 40} H{x_ca + 60} V{y_abajo}",
         "sin llave foránea: el candidato|va cifrado dentro del voto", x_paso + 14, y_abajo + 80, punteada=True)

for t in TABLAS:
    if t == "claves":
        dibujar_tabla(t, "votacion_claves.claves", punteada=True)
    else:
        dibujar_tabla(t)

# notas
xa, ya = TABLAS["claves"][0], TABLAS["claves"][1] + alto("claves") + 26
agregar(f'<text x="{xa}" y="{ya}" font-size="12.5" fill="{SUAVE}">Otra base de datos. Ningún usuario de la app</text>')
agregar(f'<text x="{xa}" y="{ya+17}" font-size="12.5" fill="{SUAVE}">la puede leer; solo los procedimientos y vistas.</text>')
xa, ya = TABLAS["auditoria"][0], TABLAS["auditoria"][1] + alto("auditoria") + 26
agregar(f'<text x="{xa}" y="{ya}" font-size="12.5" fill="{SUAVE}">Sin llaves foráneas: la llenan los triggers.</text>')
agregar(f'<text x="{xa}" y="{ya+17}" font-size="12.5" fill="{SUAVE}">usuario = la cuenta de MySQL, con USER().</text>')
xa, ya = TABLAS["usuarios"][0], TABLAS["usuarios"][1] + alto("usuarios") + 26
agregar(f'<text x="{xa}" y="{ya}" font-size="12.5" fill="{SUAVE}">Personal del tribunal. La contraseña no se guarda:</text>')
agregar(f'<text x="{xa}" y="{ya+17}" font-size="12.5" fill="{SUAVE}">solo sal + hash con scrypt.</text>')

# leyenda
ly = ALTO - 40
agregar(f'<line x1="40" y1="{ly-28}" x2="{ANCHO-40}" y2="{ly-28}" stroke="#E2E8F0"/>')
lx = 40
for marca, texto in (("PK", "llave primaria"), ("FK", "llave foránea"), ("UQ", "valor único")):
    agregar(f'<rect x="{lx}" y="{ly-12}" width="26" height="15" rx="3" fill="{COLOR_MARCA[marca]}"/>')
    agregar(f'<text x="{lx+13}" y="{ly-0.5}" font-size="10" font-weight="700" fill="white" text-anchor="middle">{marca}</text>')
    agregar(f'<text x="{lx+34}" y="{ly}" font-size="13.5" fill="{TINTA}">{texto}</text>')
    lx += 170
agregar(f'<rect x="{lx}" y="{ly-13}" width="50" height="17" rx="8" fill="#FEE2E2" stroke="{ROJO}"/>')
agregar(f'<text x="{lx+25}" y="{ly-0.5}" font-size="10" font-weight="700" fill="{ROJO}" text-anchor="middle">cifrado</text>')
agregar(f'<text x="{lx+58}" y="{ly}" font-size="13.5" fill="{TINTA}">columna cifrada</text>')
lx += 230
agregar(f'<path d="M{lx} {ly-5} H{lx+70}" stroke="{AZUL}" stroke-width="1.8" marker-start="url(#uno)" marker-end="url(#muchos)"/>')
agregar(f'<text x="{lx+82}" y="{ly}" font-size="13.5" fill="{TINTA}">relación uno a muchos (1 : N)</text>')
lx += 330
agregar(f'<path d="M{lx} {ly-5} H{lx+70}" stroke="{ROJO}" stroke-width="1.8" stroke-dasharray="7 5"/>')
agregar(f'<text x="{lx+82}" y="{ly}" font-size="13.5" fill="{TINTA}">sin llave foránea</text>')

agregar("</svg>")
open(sys.argv[1], "w", encoding="utf-8").write("\n".join(partes))
