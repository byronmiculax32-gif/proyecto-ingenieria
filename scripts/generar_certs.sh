#!/usr/bin/env bash
# Genera la CA local y el certificado del servidor (api.local) en ./certs
set -e
cd "$(dirname "$0")/../certs"

# 1. CA local
openssl req -x509 -newkey rsa:4096 -sha256 -days 365 -nodes \
  -keyout ca.key -out ca.crt -subj "/CN=CA Local IngSoft IIB" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2. Llave y CSR del servidor
openssl req -newkey rsa:2048 -nodes -keyout servidor.key \
  -out servidor.csr -subj "/CN=api.local"

# 3. Extensiones del servidor
cat > servidor.ext <<EXT
subjectAltName=DNS:api.local,DNS:localhost,IP:127.0.0.1
basicConstraints=CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
authorityKeyIdentifier=keyid,issuer
EXT

# 4. La CA firma el certificado del servidor
openssl x509 -req -in servidor.csr -CA ca.crt -CAkey ca.key \
  -CAcreateserial -out servidor.crt -days 365 -sha256 -extfile servidor.ext

# El contenedor de la API corre como usuario no root: debe poder leer la llave
chmod 644 servidor.key
echo "Certificados generados en certs/"
