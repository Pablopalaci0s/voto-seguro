# Genera el diagrama entidad-relacion (notacion de Chen) de sistema_votacion en SVG.
# Uso: python3 docs/diagramas/generar_entidad_relacion.py docs/diagramas/modelo_entidad_relacion.svg
#      magick -density 192 -background white docs/diagramas/modelo_entidad_relacion.svg -flatten docs/diagramas/modelo_entidad_relacion.png
import sys

FUENTE = "Noto Sans, Liberation Sans, sans-serif"
AZUL, AZUL_CLARO, TINTA, SUAVE, ROJO, BORDE = "#1A3A6E", "#E6ECF5", "#0F172A", "#64748B", "#B91C1C", "#334155"
ANCHO, ALTO = 1800, 1200
EW, EH = 190, 60          # tamaño de las entidades

partes = []
def agregar(s): partes.append(s)

# entidad: nombre -> (centro x, centro y)
ENT = {
    "VOTANTE": (300, 330), "ELECCIÓN": (980, 330), "CANDIDATO": (1580, 330),
    "VOTO": (980, 790), "USUARIO": (300, 700), "AUDITORÍA": (300, 960),
}
# atributos: entidad -> [(texto, x, y, es_llave, cifrado)]
ATR = {
    "VOTANTE": [("id_votante", 150, 190, True, False), ("dui", 300, 170, False, True), ("nombre", 450, 190, False, False),
                ("apellido", 150, 470, False, False), ("carrera", 300, 490, False, False), ("correo", 450, 470, False, True),
                ("fecha_registro", 92, 330, False, False)],
    "ELECCIÓN": [("id_eleccion", 840, 190, True, False), ("nombre", 980, 170, False, False), ("estado", 1120, 190, False, False),
                 ("fecha_inicio", 850, 470, False, False), ("fecha_cierre", 1110, 470, False, False)],
    "CANDIDATO": [("id_candidato", 1440, 190, True, False), ("nombre", 1590, 165, False, False), ("cargo", 1725, 200, False, False),
                  ("partido", 1450, 470, False, False), ("fotografia", 1715, 470, False, False)],
    "VOTO": [("id_voto", 770, 700, True, False), ("voto_cifrado", 740, 790, False, True), ("clave_envuelta", 760, 880, False, True),
             ("voto_bd", 900, 960, False, True), ("hash", 1050, 960, False, False), ("firma", 1180, 905, False, False)],
    "USUARIO": [("id_usuario", 110, 650, True, False), ("usuario", 110, 750, False, False),
                ("nombre_completo", 510, 650, False, False), ("rol", 510, 750, False, False),
                ("sal + hash_contrasena", 300, 815, False, False)],
    "AUDITORÍA": [("id_auditoria", 110, 910, True, False), ("usuario", 110, 1010, False, False),
                  ("accion", 510, 910, False, False), ("tabla", 510, 1010, False, False),
                  ("detalle", 215, 1085, False, False), ("fecha", 385, 1085, False, False)],
}
# relaciones: nombre, centro, entidad A, cardinalidad A, entidad B, cardinalidad B, punteada, nota
REL = [
    ("PARTICIPA", (640, 330), "VOTANTE", "N", "ELECCIÓN", "M", False, "tabla participaciones"),
    ("POSTULA", (1300, 330), "ELECCIÓN", "1", "CANDIDATO", "N", False, None),
    ("RECIBE", (980, 570), "ELECCIÓN", "1", "VOTO", "N", False, None),
    ("ELIGE", (1580, 790), "VOTO", "N", "CANDIDATO", "1", True, "cifrado: sin llave foránea"),
]
DW, DH = 150, 80          # tamaño de los rombos

def ancho_texto(t, tam=14):
    return len(t) * tam * 0.53

def borde_entidad(nombre, hacia):
    # punto del borde de la entidad en la direccion de "hacia"
    cx, cy = ENT[nombre]
    hx, hy = hacia
    dx, dy = hx - cx, hy - cy
    if dx == 0 and dy == 0:
        return cx, cy
    escala = min((EW / 2) / abs(dx) if dx else 1e9, (EH / 2) / abs(dy) if dy else 1e9)
    return cx + dx * escala, cy + dy * escala

def borde_rombo(centro, hacia):
    cx, cy = centro
    hx, hy = hacia
    dx, dy = hx - cx, hy - cy
    t = 1 / (abs(dx) / (DW / 2) + abs(dy) / (DH / 2))
    return cx + dx * t, cy + dy * t

agregar(f'<svg xmlns="http://www.w3.org/2000/svg" width="{ANCHO}" height="{ALTO}" viewBox="0 0 {ANCHO} {ALTO}" font-family="{FUENTE}">')
agregar(f'<rect width="{ANCHO}" height="{ALTO}" fill="white"/>')
agregar(f'<text x="40" y="52" font-size="26" font-weight="700" fill="{AZUL}">Diagrama entidad-relación: sistema de votación</text>')
agregar(f'<text x="40" y="84" font-size="15" fill="{SUAVE}">6 entidades y 4 relaciones (notación de Chen). El voto se relaciona con la elección, pero no con el votante: así se mantiene el secreto del voto.</text>')

# 1. lineas de los atributos
for ent, lista in ATR.items():
    for texto, x, y, llave, cif in lista:
        bx, by = borde_entidad(ent, (x, y))
        agregar(f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{x}" y2="{y}" stroke="{BORDE}" stroke-width="1.2"/>')

# 2. lineas de las relaciones y su cardinalidad
for nombre, centro, a, ca, b, cb, punteada, nota in REL:
    color = ROJO if punteada else BORDE
    estilo = 'stroke-dasharray="8 6"' if punteada else ""
    for ent, card in ((a, ca), (b, cb)):
        ex, ey = borde_entidad(ent, centro)
        rx, ry = borde_rombo(centro, ENT[ent])
        agregar(f'<line x1="{ex:.1f}" y1="{ey:.1f}" x2="{rx:.1f}" y2="{ry:.1f}" stroke="{color}" stroke-width="2" {estilo}/>')
        # la cardinalidad va cerca de la entidad, un poco a un lado de la linea
        mx, my = ex + (rx - ex) * 0.22, ey + (ry - ey) * 0.22
        if abs(rx - ex) > abs(ry - ey):
            my -= 12
        else:
            mx += 16
        agregar(f'<text x="{mx:.1f}" y="{my + 6:.1f}" font-size="19" font-weight="700" fill="{color}" text-anchor="middle">{card}</text>')

# 3. atributos (ovalos)
for ent, lista in ATR.items():
    for texto, x, y, llave, cif in lista:
        rx = ancho_texto(texto) / 2 + 18
        color = ROJO if cif else BORDE
        relleno = "#FEF2F2" if cif else "white"
        agregar(f'<ellipse cx="{x}" cy="{y}" rx="{rx:.1f}" ry="21" fill="{relleno}" stroke="{color}" stroke-width="1.4"/>')
        agregar(f'<text x="{x}" y="{y + 5}" font-size="14" fill="{ROJO if cif else TINTA}" text-anchor="middle" font-weight="{700 if llave else 400}">{texto}</text>')
        if llave:
            w = ancho_texto(texto) * 1.05
            agregar(f'<line x1="{x - w / 2:.1f}" y1="{y + 9}" x2="{x + w / 2:.1f}" y2="{y + 9}" stroke="{TINTA}" stroke-width="1.3"/>')

# 4. relaciones (rombos)
for nombre, (cx, cy), a, ca, b, cb, punteada, nota in REL:
    color = ROJO if punteada else AZUL
    estilo = 'stroke-dasharray="8 6"' if punteada else ""
    puntos = f"{cx},{cy - DH / 2} {cx + DW / 2},{cy} {cx},{cy + DH / 2} {cx - DW / 2},{cy}"
    agregar(f'<polygon points="{puntos}" fill="{"#FEF2F2" if punteada else AZUL_CLARO}" stroke="{color}" stroke-width="2" {estilo}/>')
    agregar(f'<text x="{cx}" y="{cy + 5}" font-size="14" font-weight="700" fill="{color}" text-anchor="middle">{nombre}</text>')
    if nota:
        if nombre == "ELIGE":
            agregar(f'<text x="{cx}" y="{cy + DH / 2 + 22}" font-size="13" font-style="italic" fill="{ROJO}" text-anchor="middle">{nota}</text>')
        else:
            agregar(f'<text x="{cx}" y="{cy + DH / 2 + 20}" font-size="13" font-style="italic" fill="{SUAVE}" text-anchor="middle">({nota})</text>')

# 5. entidades (rectangulos)
for nombre, (cx, cy) in ENT.items():
    agregar(f'<rect x="{cx - EW / 2}" y="{cy - EH / 2}" width="{EW}" height="{EH}" rx="4" fill="{AZUL}" stroke="{AZUL}" stroke-width="2"/>')
    agregar(f'<text x="{cx}" y="{cy + 6}" font-size="17" font-weight="700" fill="white" text-anchor="middle">{nombre}</text>')

# notas de las entidades sin relaciones
agregar(f'<text x="1130" y="590" font-size="13" font-style="italic" fill="{SUAVE}">USUARIO y AUDITORÍA no se relacionan</text>')
agregar(f'<text x="1130" y="608" font-size="13" font-style="italic" fill="{SUAVE}">con las demás entidades: el tribunal</text>')
agregar(f'<text x="1130" y="626" font-size="13" font-style="italic" fill="{SUAVE}">usa la app, y la auditoría la llenan</text>')
agregar(f'<text x="1130" y="644" font-size="13" font-style="italic" fill="{SUAVE}">los triggers.</text>')

# leyenda
ly = ALTO - 42
agregar(f'<line x1="40" y1="{ly - 34}" x2="{ANCHO - 40}" y2="{ly - 34}" stroke="#E2E8F0"/>')
x = 40
agregar(f'<rect x="{x}" y="{ly - 16}" width="70" height="28" rx="3" fill="{AZUL}"/>')
agregar(f'<text x="{x + 80}" y="{ly + 3}" font-size="14" fill="{TINTA}">entidad</text>'); x += 170
agregar(f'<polygon points="{x + 35},{ly - 18} {x + 70},{ly - 2} {x + 35},{ly + 14} {x},{ly - 2}" fill="{AZUL_CLARO}" stroke="{AZUL}" stroke-width="2"/>')
agregar(f'<text x="{x + 80}" y="{ly + 3}" font-size="14" fill="{TINTA}">relación</text>'); x += 180
agregar(f'<ellipse cx="{x + 35}" cy="{ly - 2}" rx="35" ry="15" fill="white" stroke="{BORDE}" stroke-width="1.4"/>')
agregar(f'<text x="{x + 80}" y="{ly + 3}" font-size="14" fill="{TINTA}">atributo</text>'); x += 170
agregar(f'<text x="{x}" y="{ly + 3}" font-size="14" font-weight="700" fill="{TINTA}">id</text>')
agregar(f'<line x1="{x}" y1="{ly + 7}" x2="{x + 14}" y2="{ly + 7}" stroke="{TINTA}" stroke-width="1.3"/>')
agregar(f'<text x="{x + 24}" y="{ly + 3}" font-size="14" fill="{TINTA}">llave primaria (subrayada)</text>'); x += 250
agregar(f'<ellipse cx="{x + 35}" cy="{ly - 2}" rx="35" ry="15" fill="#FEF2F2" stroke="{ROJO}" stroke-width="1.4"/>')
agregar(f'<text x="{x + 80}" y="{ly + 3}" font-size="14" fill="{TINTA}">atributo cifrado</text>'); x += 230
agregar(f'<text x="{x}" y="{ly + 3}" font-size="14" fill="{TINTA}"><tspan font-weight="700">1, N, M</tspan>: cardinalidad (uno, muchos)</text>'); x += 330
agregar(f'<line x1="{x}" y1="{ly - 2}" x2="{x + 60}" y2="{ly - 2}" stroke="{ROJO}" stroke-width="2" stroke-dasharray="8 6"/>')
agregar(f'<text x="{x + 70}" y="{ly + 3}" font-size="14" fill="{TINTA}">sin llave foránea</text>')

agregar("</svg>")
open(sys.argv[1], "w", encoding="utf-8").write("\n".join(partes))
