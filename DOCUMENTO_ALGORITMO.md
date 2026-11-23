# Algoritmo criptográfico del sistema "Voto Seguro"

**Autor:** Pablo Palacios
**Lenguaje:** Python 3 con la librería `cryptography`
**Interfaz:** página web local hecha con Flask, HTML y CSS

## 1. Arquitectura general

El sistema tiene tres partes:

1. **Votante (app.py, página Votar):** escribe su DUI y elige un candidato.
   El voto se cifra antes de mandarlo a la urna.
2. **Servidor / urna (urna.py):** revisa que el DUI sea válido y no haya votado, guarda la
   papeleta cifrada en `urna.json` y la huella del DUI en `votantes.json`.
3. **Junta electoral (página Escrutinio):** es la única que tiene la clave privada.
   Al cerrar la votación descifra las papeletas y las cuenta.

```
 Votante                       Urna (servidor)                  Junta electoral
 "Pablo Palacios"                                               clave privada RSA
     |                                                                |
     | AES-GCM con clave al azar                                     |
     | + clave AES cifrada con RSA pública                           |
     v                                                                |
 paquete cifrado  ---------->  urna.json (solo datos cifrados) ----->  descifra y cuenta
                               votantes.json (hash del DUI)   
```

## 2. Algoritmo usado: cifrado híbrido RSA-OAEP + AES-GCM

Usé el esquema del bloque 6 de clase. Se combinan dos tipos de cifrado porque cada uno
tiene una ventaja:

| | AES-GCM (simétrico) | RSA-OAEP (asimétrico) |
|---|---|---|
| Clave | una sola clave de 256 bits | par de claves pública/privada de 2048 bits |
| Ventaja | muy rápido, detecta si se modificó el mensaje | cualquiera puede cifrar con la pública, solo la junta abre con la privada |
| Uso en el sistema | cifra el voto | cifra la clave AES |

### Cifrado de un voto (función `cifrar_voto` en cripto.py)

1. El nombre del candidato se convierte a bytes (UTF-8).
   Ej.: `Pablo Palacios` → `50 61 62 6c 6f 20 50 61 6c 61 63 69 6f 73`
2. Se genera una **clave AES de 256 bits al azar**, nueva para cada voto.
3. Se genera un **nonce** de 12 bytes al azar (número que se usa una sola vez).
4. Se cifra con **AES-GCM**: `cifrado = AES-GCM(clave, nonce, voto)`.
   GCM agrega al final una etiqueta de 16 bytes que funciona como sello: si alguien
   cambia un solo bit del cifrado, al descifrar da error.
5. La clave AES se cifra con la **clave pública RSA** usando el relleno **OAEP con SHA-256**.
   En RSA esto es matemáticamente `c = m^e mod n` (con `e = 65537`), donde `m` es la clave
   AES ya con el relleno OAEP.
6. A la urna se manda solo: `nonce`, `voto_cifrado` y `clave_envuelta` (en base64).

### Descifrado (función `descifrar_voto`)

1. Con la **clave privada RSA** se descifra la clave AES: `m = c^d mod n`.
2. Con esa clave AES y el nonce guardado se descifra el voto con AES-GCM.
3. AES-GCM revisa la etiqueta; si el cifrado fue alterado lanza un error `InvalidTag`.
4. Los bytes se vuelven a texto y se obtiene el nombre del candidato.

### ¿Cómo se comprueba que el voto descifrado es el original?

- Después de votar aparece la página **Recorrido de tu voto**: se descifra el último voto y se compara con el original.
- En `pruebas.py` se hacen 24 combinaciones (6 pares de claves × 4 candidatos, el mínimo pedido es 18) y en
  todas se revisa que `descifrar(cifrar(voto)) == voto`.

## 3. Urna electrónica

- `datos/urna.json`: lista de papeletas. Cada una tiene un código al azar, el nonce,
  el voto cifrado, la clave envuelta y un **hash SHA-256** de esas tres partes.
- Nunca se guarda el nombre del candidato en texto plano.
- Los DUI van en otro archivo (`votantes.json`) y solo como hash SHA-256, así que
  no hay forma de unir un DUI con una papeleta.
- Al hacer el escrutinio las papeletas se revuelven antes de abrirlas.

## 4. ¿Cómo se evita que alguien vote dos veces?

Cada votante se identifica con su **DUI** (Documento Único de Identidad de El Salvador),
que tiene el formato `00000000-0`.

1. Se dejan solo los números del DUI (sin guion ni espacios).
2. Se revisa que tenga 9 números y que el **dígito verificador** sea correcto:
   - Los primeros 8 dígitos se multiplican por 9, 8, 7, 6, 5, 4, 3 y 2.
   - Se suman los resultados.
   - El verificador es `10 - (suma mod 10)`, y si da 10 se usa 0.
   - Ejemplo con `00016297-5`: 0·9 + 0·8 + 0·7 + 1·6 + 6·5 + 2·4 + 9·3 + 7·2 = 85,
     85 mod 10 = 5, 10 − 5 = **5** ✓
3. Se saca el hash SHA-256 del DUI.
4. Si ese hash ya está en `votantes.json`, el voto se rechaza.
5. Si no está, se guarda el voto y después se agrega el hash a la lista.

## 5. Escrutinio

1. Se presiona **Finalizar votación** (ya no se aceptan más votos).
2. Se revisa el hash de cada papeleta para ver que no se haya modificado.
3. Se descifra cada papeleta con la clave privada.
4. Se cuentan los votos por candidato y se muestra el gráfico.
5. Se comparan tres números: votantes que participaron, papeletas en la urna y votos
   contados. Si los tres son iguales el escrutinio cuadra.

## 6. Pruebas realizadas

Están en `pruebas.py` y el resultado en `evidencias/resultado_pruebas.txt`:

- 24 combinaciones de voto y clave, todas recuperan el voto original.
- El mismo voto cifrado dos veces da cifrados distintos (por la clave y nonce al azar).
- Una clave privada equivocada no puede abrir el voto.
- Si se cambia un bit del cifrado, AES-GCM lo detecta.
- Emisión de un voto válido.
- Intento de votar dos veces con el mismo DUI (rechazado).
- Un DUI con el dígito verificador equivocado o incompleto es rechazado.
- El voto queda guardado cifrado (ni el candidato ni el DUI aparecen en los archivos).
- Descifrado correcto de un voto.
- Cierre de la elección, resultados y que ya no se pueda votar.
- Votos registrados = votos contados.
- El hash SHA-256 detecta una papeleta modificada.

## 7. Limitaciones de seguridad

Es un sistema académico, así que tiene varias debilidades que conozco:

- **La clave privada se guarda sin contraseña** en `datos/claves/privada.pem`. Quien tenga
  acceso a la computadora puede descifrar los votos antes de tiempo. En un sistema real
  se dividiría entre varios miembros de la junta.
- **El servidor es el mismo programa que la junta.** En la vida real estarían separados.
- **No se verifica que el DUI exista de verdad.** El sistema solo revisa el dígito
  verificador, así que alguien podría inventar otro DUI válido y votar otra vez.
  Haría falta un padrón electoral con los DUI registrados.
- **El hash del DUI se puede adivinar.** Solo hay 100 millones de DUI posibles, así que
  una computadora podría probarlos todos y saber qué DUI votaron. Se podría mejorar
  agregando una "sal" secreta antes de sacar el hash.
- **El hash de las papeletas lo puede recalcular un atacante** que modifique el archivo.
  Para evitarlo habría que firmar cada papeleta (por ejemplo con Ed25519 o RSA-PSS).
- **El orden de los votos en urna.json** coincide con el orden en que se votó. Si alguien
  anotó a qué hora votó cada persona podría intentar relacionarlos.
- **El envío al servidor es simulado**, no hay red real ni TLS.
- El recorrido del voto muestra la clave AES del voto solo para que se entienda el proceso;
  un sistema real nunca la mostraría.
