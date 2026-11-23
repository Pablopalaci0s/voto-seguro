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
python app.py
```

Después abre en el navegador: http://127.0.0.1:8000

Para apagarlo, presiona `Ctrl + C` en la terminal.

Para correr las pruebas:

```bash
python pruebas.py
```

El resultado queda guardado en `evidencias/resultado_pruebas.txt`.

## Archivos

| Archivo | Qué hace |
|---|---|
| `app.py` | El servidor web con Flask (páginas de Votar, Urna, Escrutinio y Admin) |
| `templates/` | Las páginas HTML. `recorrido.html` muestra el recorrido del voto después de votar |
| `static/estilos.css` | Los colores y el diseño |
| `cripto.py` | Generar claves, cifrar y descifrar votos, sacar hash SHA-256 |
| `urna.py` | Guarda los votos cifrados, controla quién ya votó y hace el conteo |
| `pruebas.py` | Las 18 combinaciones de voto y clave + las situaciones obligatorias |
| `DOCUMENTO_ALGORITMO.md` | Explicación del algoritmo y sus limitaciones |

La primera vez que se abre la app se crea la carpeta `datos/` con las claves y los JSON.
