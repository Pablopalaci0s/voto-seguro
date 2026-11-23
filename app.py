# Interfaz del sistema de votacion hecha con Streamlit.
# Para abrirla:  streamlit run app.py

import json
import time

import pandas as pd
import streamlit as st

import cripto
import urna


st.set_page_config(page_title="Voto Seguro", page_icon="🗳️", layout="wide")


# ---------- estilos ----------
# un poco de CSS para que se vea como una pagina de tribunal electoral

st.markdown("""
<style>
    .block-container { padding-top: 3.5rem; max-width: 1100px; }

    .encabezado {
        background: #0B3D91;
        color: white;
        padding: 22px 28px;
        border-radius: 10px;
        margin-bottom: 24px;
        border-bottom: 5px solid #C9A227;
    }
    .encabezado h1 { color: white; margin: 0; font-size: 1.8rem; }
    .encabezado p  { color: #D6E0F5; margin: 4px 0 0 0; }

    .tarjeta {
        text-align: center;
        padding: 18px 10px 6px 10px;
    }
    .iniciales {
        width: 72px; height: 72px;
        border-radius: 50%;
        background: #E8EEF8;
        color: #0B3D91;
        font-size: 1.6rem;
        font-weight: 700;
        display: flex; align-items: center; justify-content: center;
        margin: 0 auto 10px auto;
        border: 2px solid #0B3D91;
    }
    .elegido .iniciales { background: #0B3D91; color: white; }
    .nombre { font-weight: 600; font-size: 1.05rem; color: #1B2A41; }

    .paso {
        border-left: 4px solid #0B3D91;
        background: #F2F5FA;
        padding: 12px 16px;
        border-radius: 0 8px 8px 0;
        margin: 14px 0 6px 0;
    }
    .paso b { color: #0B3D91; }
    .numero {
        display: inline-block;
        background: #0B3D91; color: white;
        width: 26px; height: 26px; line-height: 26px;
        border-radius: 50%; text-align: center;
        font-weight: 700; margin-right: 8px;
    }
</style>
""", unsafe_allow_html=True)


def encabezado(titulo, subtitulo):
    st.markdown(
        '<div class="encabezado"><h1>' + titulo + '</h1><p>' + subtitulo + '</p></div>',
        unsafe_allow_html=True,
    )


def titulo_paso(numero, texto):
    st.markdown(
        '<div class="paso"><span class="numero">' + str(numero) + '</span><b>' + texto + '</b></div>',
        unsafe_allow_html=True,
    )


def iniciales(nombre):
    partes = nombre.split()
    return (partes[0][0] + partes[-1][0]).upper()


# ---------- preparar todo la primera vez ----------

# si no hay claves todavia, las creo para que la app funcione desde el inicio
privada, publica = cripto.cargar_claves()
if privada is None:
    privada, publica = cripto.generar_claves()
    cripto.guardar_claves(privada, publica)
    urna.iniciar_eleccion()

estado = urna.estado_eleccion()

# cosas que tienen que recordarse entre clics
if "ultimo_voto" not in st.session_state:
    st.session_state.ultimo_voto = None
if "seleccion" not in st.session_state:
    st.session_state.seleccion = None
if "votos_sesion" not in st.session_state:
    # lo uso para limpiar la casilla del carnet despues de cada voto
    st.session_state.votos_sesion = 0


# ---------- menu lateral ----------

st.sidebar.markdown("### 🗳️ Voto Seguro")
st.sidebar.caption("Tribunal Electoral Estudiantil")

pagina = st.sidebar.radio(
    "Menú",
    ["Votar", "Urna electrónica", "Escrutinio", "Administración"],
    label_visibility="collapsed",
)

st.sidebar.divider()
if estado["abierta"]:
    st.sidebar.success("Votación abierta")
else:
    st.sidebar.error("Votación cerrada")

# lo dejo en un espacio reservado para poder actualizarlo justo despues de votar
contador = st.sidebar.empty()
contador.metric("Votos en la urna", urna.total_votos())
st.sidebar.caption("Cifrado: RSA-OAEP + AES-GCM")
st.sidebar.caption("Clave pública: " + cripto.huella_clave_publica(publica))


# ---------- recorrido del voto ----------
# muestra las 6 etapas por las que pasa un voto

def mostrar_recorrido(pasos, entrada):
    st.subheader("Recorrido de tu voto")
    st.caption("Así cambió la información desde que elegiste hasta que se puede contar.")

    titulo_paso(1, "Voto original")
    col1, col2 = st.columns(2)
    with col1:
        st.write("Opción elegida:")
        st.code(pasos["voto_original"], language=None, wrap_lines=True)
    with col2:
        st.write("El mismo texto en bytes:")
        st.code(pasos["voto_en_bytes"], language=None, wrap_lines=True)

    titulo_paso(2, "Proceso de cifrado")
    col1, col2 = st.columns(2)
    with col1:
        st.write("Clave AES de 256 bits (nueva para este voto):")
        st.code(pasos["clave_aes"], language=None, wrap_lines=True)
        st.write("Nonce de 12 bytes:")
        st.code(pasos["nonce"], language=None, wrap_lines=True)
    with col2:
        st.markdown(
            "- El voto se cifra con **AES-GCM** usando esa clave y el nonce.\n"
            "- GCM agrega una etiqueta de 16 bytes que detecta cualquier cambio.\n"
            "- La clave AES se cifra con la **clave pública RSA** del tribunal "
            "(RSA-OAEP), así solo el tribunal puede abrirla."
        )

    titulo_paso(3, "Voto cifrado")
    st.write("Resultado de AES-GCM en hexadecimal (ya no se puede leer):")
    st.code(pasos["voto_cifrado_hex"], language=None, wrap_lines=True)
    with st.expander("Ver la clave AES envuelta con RSA"):
        st.code(pasos["clave_envuelta"], language=None, wrap_lines=True)

    titulo_paso(4, "Urna electrónica")
    st.write("Esto es lo que quedó guardado en urna.json. No aparece tu carnet ni el candidato:")
    st.code(json.dumps(entrada, indent=2), language="json", wrap_lines=True)

    titulo_paso(5, "Descifrado")
    st.write("Con la clave privada RSA se recupera la clave AES, y con ella el voto:")
    descifrado = cripto.descifrar_voto(entrada, privada)
    st.code(descifrado, language=None, wrap_lines=True)
    if descifrado == pasos["voto_original"]:
        st.success("El voto descifrado es igual al voto original ✔")
    else:
        st.error("El voto descifrado NO coincide con el original")

    titulo_paso(6, "Escrutinio")
    st.write("Al cerrar la votación se hace lo mismo con todas las papeletas y se "
             "cuentan los votos. Los resultados están en la página **Escrutinio**.")


# =====================================================================
# PAGINA: VOTAR
# =====================================================================
if pagina == "Votar":
    encabezado("Elección estudiantil 2026", "Elige un candidato y emite tu voto. Tu voto se cifra antes de guardarse.")

    if not estado["abierta"]:
        st.warning("La votación ya terminó. Revisa los resultados en Escrutinio.")
        st.stop()

    # paso 1: el carnet
    st.markdown("**1. Identificación del votante**")
    carnet = st.text_input(
        "Número de carnet",
        placeholder="Ej. PP24001",
        key="carnet_" + str(st.session_state.votos_sesion),
    )

    # paso 2: elegir candidato en tarjetas
    st.markdown("**2. Elige un candidato**")
    columnas = st.columns(len(urna.CANDIDATOS))
    for col, candidato in zip(columnas, urna.CANDIDATOS):
        with col:
            with st.container(border=True):
                elegido = st.session_state.seleccion == candidato
                clase = "tarjeta elegido" if elegido else "tarjeta"
                st.markdown(
                    '<div class="' + clase + '"><div class="iniciales">' + iniciales(candidato) +
                    '</div><div class="nombre">' + candidato + '</div></div>',
                    unsafe_allow_html=True,
                )
                texto = "✓ Seleccionado" if elegido else "Elegir"
                tipo = "primary" if elegido else "secondary"
                if st.button(texto, key="btn_" + candidato, type=tipo, use_container_width=True):
                    st.session_state.seleccion = candidato
                    st.rerun()

    # paso 3: emitir
    st.markdown("**3. Confirma tu voto**")
    if st.session_state.seleccion:
        st.write("Vas a votar por: **" + st.session_state.seleccion + "**")

    if st.button("Emitir voto", type="primary"):
        if st.session_state.seleccion is None:
            st.error("Primero selecciona un candidato.")
        else:
            ok, mensaje, pasos, entrada = urna.emitir_voto(carnet, st.session_state.seleccion, publica)

            if not ok:
                st.error(mensaje)
            else:
                # una pequeña animacion para simular el envio al servidor
                with st.status("Enviando tu voto...", expanded=True) as caja:
                    st.write("💻 Votante: cifrando el voto en el equipo...")
                    time.sleep(0.6)
                    st.write("📡 Enviando el paquete cifrado al servidor...")
                    time.sleep(0.6)
                    st.write("🗄️ Servidor: guardando la papeleta en la urna...")
                    time.sleep(0.6)
                    caja.update(label="Voto recibido", state="complete")

                contador.metric("Votos en la urna", urna.total_votos())
                st.session_state.ultimo_voto = {
                    "pasos": pasos,
                    "entrada": entrada,
                    "mensaje": mensaje,
                }
                # dejo todo limpio para el siguiente votante
                st.session_state.seleccion = None
                st.session_state.votos_sesion += 1
                st.rerun()

    # despues de votar se muestra la confirmacion y el recorrido
    if st.session_state.ultimo_voto is not None:
        st.divider()
        voto = st.session_state.ultimo_voto
        st.success(voto["mensaje"] + "  Comprobante de papeleta: **" + voto["entrada"]["papeleta"] + "**")
        mostrar_recorrido(voto["pasos"], voto["entrada"])


# =====================================================================
# PAGINA: URNA
# =====================================================================
elif pagina == "Urna electrónica":
    encabezado("Urna electrónica", "Papeletas guardadas. Todo está cifrado y no tiene datos del votante.")

    papeletas = urna.leer_urna()
    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            st.metric("Votos registrados en la urna", len(papeletas))
    with col2:
        with st.container(border=True):
            st.metric("Carnets que ya votaron", urna.total_votantes())

    if len(papeletas) == 0:
        st.info("La urna está vacía.")
    else:
        tabla = pd.DataFrame([
            {
                "Papeleta": p["papeleta"],
                "Voto cifrado": p["voto_cifrado"][:30] + "...",
                "Hash SHA-256": p["hash"][:20] + "...",
            }
            for p in papeletas
        ])
        st.dataframe(tabla, use_container_width=True, hide_index=True)

        if st.button("Verificar integridad de la urna", type="primary"):
            malas = urna.verificar_integridad()
            if len(malas) == 0:
                st.success("Todas las papeletas están intactas. Ningún hash cambió.")
            else:
                st.error("Papeletas alteradas: " + ", ".join(malas))

    st.caption("Los carnets se guardan aparte (votantes.json) y solo como hash, "
               "así no se pueden unir con las papeletas.")


# =====================================================================
# PAGINA: ESCRUTINIO
# =====================================================================
elif pagina == "Escrutinio":
    encabezado("Escrutinio", "Descifrado y conteo de los votos al cerrar la elección.")

    if estado["abierta"]:
        st.info("Para contar los votos primero hay que cerrar la votación. "
                "Después de cerrarla ya no se aceptan más votos.")
        if st.button("Finalizar votación", type="primary"):
            urna.cerrar_eleccion()
            st.rerun()
        st.stop()

    st.caption("Votación iniciada: " + str(estado["inicio"]) + "  |  cerrada: " + str(estado["cierre"]))
    resultado = urna.escrutinio(privada)

    # resultados por candidato
    columnas = st.columns(len(urna.CANDIDATOS))
    for col, candidato in zip(columnas, urna.CANDIDATOS):
        with col:
            with st.container(border=True):
                st.metric(candidato, resultado["conteo"][candidato])

    datos_grafico = pd.DataFrame({
        "Candidato": list(resultado["conteo"].keys()),
        "Votos": list(resultado["conteo"].values()),
    })
    st.bar_chart(datos_grafico, x="Candidato", y="Votos", color="#0B3D91", horizontal=True, height=260)

    # quien gano (o si hubo empate)
    mayor = max(resultado["conteo"].values())
    ganadores = [c for c, v in resultado["conteo"].items() if v == mayor]
    if mayor == 0:
        st.info("No hubo votos.")
    elif len(ganadores) == 1:
        palabra = "voto" if mayor == 1 else "votos"
        st.success("Ganador: **" + ganadores[0] + "** con " + str(mayor) + " " + palabra)
    else:
        st.warning("Empate entre: " + ", ".join(ganadores))

    # la comprobacion que pide el proyecto
    st.subheader("Verificación")
    col1, col2, col3 = st.columns(3)
    col1.metric("Votantes que participaron", resultado["votantes"])
    col2.metric("Papeletas en la urna", resultado["registrados"])
    col3.metric("Votos contados", resultado["contados"])

    if resultado["registrados"] == resultado["contados"] == resultado["votantes"]:
        st.success("Los votos registrados coinciden con los votos contados ✔")
    else:
        st.error("Hay diferencia entre los votos registrados y los contados")

    for error in resultado["errores"]:
        st.error(error)

    with st.expander("Ver cada papeleta descifrada"):
        st.dataframe(pd.DataFrame(resultado["detalle"]), use_container_width=True, hide_index=True)


# =====================================================================
# PAGINA: ADMINISTRACION
# =====================================================================
elif pagina == "Administración":
    encabezado("Administración", "Claves del tribunal y reinicio de la elección.")

    with st.container(border=True):
        st.markdown("**Claves del tribunal electoral**")
        st.write("Huella de la clave pública actual: `" + cripto.huella_clave_publica(publica) + "`")
        with st.expander("Ver clave pública"):
            with open(cripto.RUTA_PUBLICA, "r") as f:
                st.code(f.read(), language=None, wrap_lines=True)

    with st.container(border=True):
        st.markdown("**Nueva elección**")
        st.write("Genera un par de claves RSA nuevo y vacía la urna y la lista de votantes.")
        st.warning("Si cambias las claves, los votos viejos ya no se podrían descifrar. "
                   "Por eso esta opción borra todo.")

        confirmar = st.checkbox("Sí, quiero borrar todo y empezar una elección nueva")
        if st.button("Generar claves y reiniciar", type="primary", disabled=not confirmar):
            nueva_privada, nueva_publica = cripto.generar_claves()
            cripto.guardar_claves(nueva_privada, nueva_publica)
            urna.iniciar_eleccion()
            st.session_state.ultimo_voto = None
            st.session_state.seleccion = None
            st.rerun()
