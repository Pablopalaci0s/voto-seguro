# Voto Seguro

Sistema básico de votación electrónica para el proyecto final de Criptografía.
Los votos se cifran con **RSA-OAEP + AES-GCM** antes de guardarse en la urna y se
descifran solo en el escrutinio.

Autor: Pablo Palacios

## Cómo correrlo

Necesitas Python 3.9 o más nuevo.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Se abre solo en el navegador (http://localhost:8501).

Para correr las pruebas:

```bash
python pruebas.py
```

El resultado queda guardado en `evidencias/resultado_pruebas.txt`.

## Archivos

| Archivo | Qué hace |
|---|---|
| `app.py` | La interfaz (páginas de Votar, Urna, Escrutinio y Administración; el recorrido del voto aparece en Votar después de emitirlo) |
| `cripto.py` | Generar claves, cifrar y descifrar votos, sacar hash SHA-256 |
| `urna.py` | Guarda los votos cifrados, controla quién ya votó y hace el conteo |
| `pruebas.py` | Las 18 combinaciones de voto y clave + las situaciones obligatorias |
| `DOCUMENTO_ALGORITMO.md` | Explicación del algoritmo y sus limitaciones |

La primera vez que se abre la app se crea la carpeta `datos/` con las claves y los JSON.
