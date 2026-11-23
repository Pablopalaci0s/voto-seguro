# Interfaz del sistema de votacion hecha con Streamlit.
# Para abrirla:  streamlit run app.py

import json
import time

import pandas as pd
import streamlit as st

import cripto
import urna


st.set_page_config(page_title="Voto Seguro", page_icon="🗳️", layout="wide")


# ---------- preparar todo la primera vez ----------

# si no hay claves todavia, las creo para que la app funcione desde el inicio
privada, publica = cripto.cargar_claves()
if privada is None:
    privada, publica = cripto.generar_claves()
    cripto.guardar_claves(privada, publica)
    urna.iniciar_eleccion()

estado = urna.estado_eleccion()

# aqui guardo el ultimo voto para poder mostrar su recorrido
if "ultimo_voto" not in st.session_state:
    st.session_state.ultimo_voto = None


# ---------- menu lateral ----------

st.sidebar.title("🗳️ Voto Seguro")
st.sidebar.caption("Elección estudiantil con RSA-OAEP + AES-GCM")

pagina = st.sidebar.radio(
    "Ir a",
    ["Votar", "Recorrido del voto", "Urna electrónica", "Escrutinio", "Administración"],
)

st.sidebar.divider()
if estado["abierta"]:
    st.sidebar.success("Votación abierta")
else:
    st.sidebar.error("Votación cerrada")
# lo dejo en un espacio reservado para poder actualizarlo justo despues de votar
contador = st.sidebar.empty()
contador.metric("Votos en la urna", urna.total_votos())
st.sidebar.caption("Clave pública: " + cripto.huella_clave_publica(publica))


# =====================================================================
# PAGINA: VOTAR
# =====================================================================
if pagina == "Votar":
    st.title("Emitir voto")

    if not estado["abierta"]:
        st.warning("La votación ya terminó. Revisa los resultados en Escrutinio.")
        st.stop()

    carnet = st.text_input("Número de carnet del votante", placeholder="Ej. PP24001")
    candidato = st.radio("Elige un candidato", urna.CANDIDATOS, index=None)

    if st.button("Emitir voto", type="primary"):
        if candidato is None:
            st.error("Primero selecciona un candidato.")
        else:
            ok, mensaje, pasos, entrada = urna.emitir_voto(carnet, candidato, publica)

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
                st.success(mensaje)
                st.info("Comprobante de papeleta: **" + entrada["papeleta"] + "**")
                st.session_state.ultimo_voto = {"pasos": pasos, "entrada": entrada}
                st.caption("Ve a 'Recorrido del voto' para ver cómo cambió tu voto.")


# =====================================================================
# PAGINA: RECORRIDO DEL VOTO
# =====================================================================
elif pagina == "Recorrido del voto":
    st.title("Recorrido del voto")

    if st.session_state.ultimo_voto is None:
        st.info("Todavía no se ha emitido un voto en esta sesión. Vota primero y regresa aquí.")
        st.stop()

    pasos = st.session_state.ultimo_voto["pasos"]
    entrada = st.session_state.ultimo_voto["entrada"]

    st.subheader("1. Voto original")
    st.write("Lo que eligió el votante:")
    st.code(pasos["voto_original"], language=None)
    st.write("El mismo texto convertido a bytes (así lo ve la computadora):")
    st.code(pasos["voto_en_bytes"], language=None)

    st.subheader("2. Proceso de cifrado")
    col1, col2 = st.columns(2)
    with col1:
        st.write("Clave AES de 256 bits (nueva para este voto):")
        st.code(pasos["clave_aes"], language=None)
        st.write("Nonce de 12 bytes:")
        st.code(pasos["nonce"], language=None)
    with col2:
        st.markdown(
            "- Se cifra el voto con **AES-GCM** usando la clave y el nonce.\n"
            "- GCM agrega una etiqueta de 16 bytes que detecta cambios.\n"
            "- La clave AES se cifra con la **clave pública RSA** de la junta "
            "(RSA-OAEP). Así solo la junta puede abrirla."
        )

    st.subheader("3. Voto cifrado")
    st.write("Resultado de AES-GCM en hexadecimal (ya no se puede leer):")
    st.code(pasos["voto_cifrado_hex"], language=None)
    st.write("Clave AES envuelta con RSA (en base64):")
    st.code(pasos["clave_envuelta"], language=None)

    st.subheader("4. Urna electrónica")
    st.write("Esto es exactamente lo que quedó guardado en urna.json. "
             "No aparece el carnet ni el nombre del candidato:")
    st.code(json.dumps(entrada, indent=2), language="json")

    st.subheader("5. Descifrado")
    st.write("Con la clave privada RSA se recupera la clave AES y después el voto.")
    descifrado = cripto.descifrar_voto(entrada, privada)
    st.code(descifrado, language=None)
    if descifrado == pasos["voto_original"]:
        st.success("El voto descifrado es igual al voto original ✔")
    else:
        st.error("El voto descifrado NO coincide con el original")

    st.subheader("6. Escrutinio")
    st.write("Al cerrar la votación se hace esto mismo con todas las papeletas "
             "y se cuentan los votos. Mira la página de Escrutinio.")


# =====================================================================
# PAGINA: URNA
# =====================================================================
elif pagina == "Urna electrónica":
    st.title("Urna electrónica")

    papeletas = urna.leer_urna()
    col1, col2 = st.columns(2)
    col1.metric("Votos registrados en la urna", len(papeletas))
    col2.metric("Carnets que ya votaron", urna.total_votantes())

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

        if st.button("Verificar integridad de la urna"):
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
    st.title("Escrutinio")

    if estado["abierta"]:
        st.write("Para contar los votos primero hay que cerrar la votación.")
        if st.button("Finalizar votación", type="primary"):
            urna.cerrar_eleccion()
            st.rerun()
        st.stop()

    st.caption("Votación iniciada: " + str(estado["inicio"]) + "  |  cerrada: " + str(estado["cierre"]))
    resultado = urna.escrutinio(privada)

    # resultados por candidato
    columnas = st.columns(len(urna.CANDIDATOS))
    for col, candidato in zip(columnas, urna.CANDIDATOS):
        col.metric(candidato, resultado["conteo"][candidato])

    datos_grafico = pd.DataFrame({
        "Candidato": list(resultado["conteo"].keys()),
        "Votos": list(resultado["conteo"].values()),
    })
    st.bar_chart(datos_grafico, x="Candidato", y="Votos")

    # quien gano (o si hubo empate)
    mayor = max(resultado["conteo"].values())
    ganadores = [c for c, v in resultado["conteo"].items() if v == mayor]
    if mayor == 0:
        st.info("No hubo votos.")
    elif len(ganadores) == 1:
        st.success("Ganador: **" + ganadores[0] + "** con " + str(mayor) + " votos")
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
    st.title("Administración")

    st.subheader("Claves de la junta electoral")
    st.write("Huella de la clave pública actual: `" + cripto.huella_clave_publica(publica) + "`")

    with st.expander("Ver clave pública"):
        with open(cripto.RUTA_PUBLICA, "r") as f:
            st.code(f.read(), language=None)

    st.subheader("Nueva elección")
    st.write("Genera un par de claves RSA nuevo y vacía la urna y la lista de votantes.")
    st.warning("Si cambias las claves, los votos viejos ya no se podrían descifrar. "
               "Por eso esta opción borra todo.")

    confirmar = st.checkbox("Sí, quiero borrar todo y empezar una elección nueva")
    if st.button("Generar claves y reiniciar", disabled=not confirmar):
        nueva_privada, nueva_publica = cripto.generar_claves()
        cripto.guardar_claves(nueva_privada, nueva_publica)
        urna.iniciar_eleccion()
        st.session_state.ultimo_voto = None
        st.rerun()
