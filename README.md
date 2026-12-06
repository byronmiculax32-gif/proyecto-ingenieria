# Mensajería segura de A a B

Proyecto de Trimestre, Ingeniería de Software II B. Un sitio HTTPS con certificado de una CA local y una API REST por la que el Punto A envía mensajes al Punto B con **cifrado híbrido**: AES-256-GCM para el mensaje, RSA-OAEP para proteger la clave AES y RSA-PSS (SHA-256) para firmar.

## Cómo funciona

1. Cada nodo (A y B) genera su par RSA-2048 y registra su clave pública en la API.
2. A genera una clave AES-256 y un nonce de 12 bytes nuevos, y cifra el mensaje con AES-GCM.
3. A cifra la clave AES con la pública de B (RSA-OAEP) y firma `clave_cifrada + nonce + mensaje_cifrado` con su privada (RSA-PSS).
4. A envía el paquete JSON (todo en Base64) a la API por HTTPS. La API solo guarda y reenvía: **nunca ve el texto plano**.
5. B descarga el paquete, verifica la firma con la pública de A, descifra la clave AES con su privada y descifra el mensaje.

| Método | Endpoint | Función |
| --- | --- | --- |
| POST | `/api/claves` | Registrar clave pública |
| GET | `/api/claves/{nodo}` | Obtener clave pública |
| POST | `/api/mensajes` | Enviar paquete cifrado |
| GET | `/api/mensajes/{nodo}` | Recibir mensajes (se entregan una sola vez) |

## Requisitos

- Docker Desktop (en Windows con WSL2) y OpenSSL 3.x en el PATH.

## Levantar todo

**1. Certificados** (desde la carpeta del proyecto)

```powershell
# Windows (PowerShell)
.\scripts\generar_certs.ps1
```
```bash
# Linux / macOS / Git Bash
./scripts/generar_certs.sh
```

**2. Contenedores**

```
docker compose up -d --build
```

**3. Prueba: A envía, B recibe**

```
docker compose exec punto-a python cliente.py registrar
docker compose exec punto-b python cliente.py registrar
docker compose exec punto-a python cliente.py enviar B "Hola B, este es un mensaje secreto de A"
docker compose exec punto-b python cliente.py recibir
```

Resultado esperado en B: `Firma de A: VÁLIDA` y el mensaje original descifrado.

**4. Verificar TLS con la CA propia**

```
openssl s_client -connect localhost:8443 -CAfile certs/ca.crt -brief
```

Debe mostrar `Protocol version: TLSv1.3`, `Ciphersuite: TLS_AES_256_GCM_SHA384`, `Peer certificate: CN=api.local` y `Verification: OK`. Cuando se quede esperando, presiona `Ctrl+C` para salir (el error `unexpected eof` del final es normal: no se envió ninguna petición HTTP).

Para comprobar que sin la CA el certificado no es confiable:

```
curl.exe https://localhost:8443/api/claves/A
```

Debe fallar con el error 60 (certificado no confiable), igual que un navegador antes de confiar en `ca.crt`.

Si quieres probar un endpoint con la CA usando `curl.exe` en Windows, agrega `--ssl-no-revoke` (una CA local no tiene servicio de revocación):

```
curl.exe --ssl-no-revoke --cacert certs/ca.crt https://localhost:8443/api/claves/A
```

Para ver el candado en el navegador: importar `certs/ca.crt` como entidad raíz de confianza y agregar `127.0.0.1 api.local` al archivo hosts.

**Apagar:** `docker compose down -v`

## Ejecutar sin Docker (alternativa)

```powershell
pip install -r api/requirements.txt -r cliente/requirements.txt
# Terminal 1: API
$env:CERT="certs\servidor.crt"; $env:KEY="certs\servidor.key"; $env:PORT="8443"; python api\app.py
# Terminal 2: clientes (repetir con NODO="B" y LLAVES="llaves_b")
$env:API="https://localhost:8443"; $env:CA="certs\ca.crt"
$env:NODO="A"; $env:LLAVES="llaves_a"; python cliente\cliente.py registrar
```
En Linux/macOS usa `export VARIABLE=valor`.

## Seguridad

- Las llaves privadas (`ca.key`, `servidor.key`, `*_privada.pem`) están en `.gitignore` y no se suben al repositorio.
- Las llaves de A y B viven en volúmenes Docker distintos; cada nodo solo ve la suya.
- El nonce de AES-GCM se genera nuevo con `os.urandom(12)` en cada mensaje.
- Si alguien altera el paquete en tránsito, B lo descarta por firma inválida.
- La API valida nombres de nodo y campos, y limita el tamaño de la petición a 1 MB.
- Limitación: la API guarda los mensajes en memoria, así que se pierden al reiniciarla. Es un prototipo académico.
- Limitación: cualquier cliente puede registrar la clave de un nodo; no hay autenticación de nodos (mTLS sería la mejora).


