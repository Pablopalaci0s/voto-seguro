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

Para cerrar la votación o reiniciar la elección se pide la contraseña del tribunal.
Por defecto es `tribunal2026`. Se puede cambiar antes de abrir la app:

```bash
export VOTO_CLAVE_ADMIN="otra-clave"
```

Para correr las pruebas:

```bash
python pruebas.py
```

Los resultados salen en la terminal.

## DUI de prueba

El sistema revisa el dígito verificador del DUI. Estos números son inventados pero
válidos, sirven para la demostración:

```
52601815-7   90830166-1   13186091-3   39099603-2
08246281-4   94821993-5   51819093-7   78657975-9
78778932-3
```

Los candidatos están en la lista `CANDIDATOS` de `urna.py`.

## Archivos

| Archivo | Qué hace |
|---|---|
| `app.py` | El servidor web con Flask (páginas de Votar, Urna, Escrutinio y Admin) |
| `templates/` | Las páginas HTML. `recorrido.html` muestra el recorrido del voto después de votar |
| `static/estilos.css` | Los colores y el diseño |
| `static/logo.png` | Logo de ESINTEC |
| `cripto.py` | Generar claves, cifrar y descifrar votos, sacar hash SHA-256 y sellos HMAC |
| `urna.py` | Guarda los votos cifrados, controla quién ya votó y hace el conteo |
| `pruebas.py` | Las 24 combinaciones de voto y clave (mínimo pedido: 18) + las situaciones obligatorias + los ataques de la revisión de seguridad |

La primera vez que se abre la app se crea la carpeta `datos/` con las claves y los JSON.
