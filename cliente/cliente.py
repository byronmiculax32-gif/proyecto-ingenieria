"""Cliente del Punto A / Punto B: cifrado híbrido (AES-256-GCM + RSA-OAEP) y firma RSA-PSS.

Uso:
  python cliente.py registrar
  python cliente.py enviar DESTINO "texto"
  python cliente.py recibir
Variables: NODO (A o B), API, CA, LLAVES
"""
import base64
import json
import os
import sys

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NODO = os.environ.get("NODO", "A")
API = os.environ.get("API", "https://api.local").rstrip("/")
CA = os.environ.get("CA", "/certs/ca.crt")
LLAVES = os.environ.get("LLAVES", "/llaves")

OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
PSS = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH)

b64 = lambda b: base64.b64encode(b).decode()
unb64 = lambda s: base64.b64decode(s.encode())


def cargar_o_crear_llaves():
    os.makedirs(LLAVES, exist_ok=True)
    ruta = os.path.join(LLAVES, f"{NODO}_privada.pem")
    if os.path.exists(ruta):
        with open(ruta, "rb") as f:
            return serialization.load_pem_private_key(f.read(), password=None)
    privada = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = privada.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    print(f"[{NODO}] Par RSA-2048 generado")
    return privada


def pem_publica(privada):
    return privada.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()


def clave_publica_de(nodo):
    r = requests.get(f"{API}/api/claves/{nodo}", verify=CA, timeout=10)
    r.raise_for_status()
    return serialization.load_pem_public_key(r.json()["clave_publica"].encode())


def registrar(privada):
    r = requests.post(f"{API}/api/claves", json={"nodo": NODO, "clave_publica": pem_publica(privada)},
                      verify=CA, timeout=10)
    r.raise_for_status()
    print(f"[{NODO}] Clave pública registrada en la API")


def enviar(privada, destino, texto):
    clave_aes = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)  # nuevo en cada mensaje
    cifrado = AESGCM(clave_aes).encrypt(nonce, texto.encode(), None)
    clave_cifrada = clave_publica_de(destino).encrypt(clave_aes, OAEP)
    firma = privada.sign(clave_cifrada + nonce + cifrado, PSS, hashes.SHA256())
    paquete = {
        "origen": NODO, "destino": destino,
        "clave_cifrada": b64(clave_cifrada), "nonce": b64(nonce),
        "mensaje_cifrado": b64(cifrado), "firma": b64(firma),
    }
    r = requests.post(f"{API}/api/mensajes", json=paquete, verify=CA, timeout=10)
    r.raise_for_status()
    print(f"[{NODO}] Mensaje: {texto!r}")
    print(f"[{NODO}] AES-256-GCM  nonce={paquete['nonce']}")
    print(f"[{NODO}] Clave AES envuelta con RSA-OAEP: {paquete['clave_cifrada'][:40]}...")
    print(f"[{NODO}] Firma RSA-PSS: {paquete['firma'][:40]}...")
    print(f"[{NODO}] Enviado a {destino}")


def recibir(privada):
    r = requests.get(f"{API}/api/mensajes/{NODO}", verify=CA, timeout=10)
    r.raise_for_status()
    lista = r.json()["mensajes"]
    if not lista:
        print(f"[{NODO}] Sin mensajes nuevos")
    for p in lista:
        clave_cifrada, nonce, cifrado, firma = (unb64(p[k]) for k in
                                                ("clave_cifrada", "nonce", "mensaje_cifrado", "firma"))
        try:
            clave_publica_de(p["origen"]).verify(firma, clave_cifrada + nonce + cifrado, PSS, hashes.SHA256())
        except InvalidSignature:
            print(f"[{NODO}] Firma de {p['origen']}: INVÁLIDA (mensaje descartado)")
            continue
        print(f"[{NODO}] Firma de {p['origen']}: VÁLIDA")
        try:
            clave_aes = privada.decrypt(clave_cifrada, OAEP)
            texto = AESGCM(clave_aes).decrypt(nonce, cifrado, None).decode()
        except Exception:
            print(f"[{NODO}] No se pudo descifrar (clave o datos alterados)")
            continue
        print(f"[{NODO}] Mensaje descifrado: {texto!r}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("registrar", "enviar", "recibir"):
        sys.exit(__doc__)
    priv = cargar_o_crear_llaves()
    cmd = sys.argv[1]
    if cmd == "registrar":
        registrar(priv)
    elif cmd == "enviar":
        if len(sys.argv) != 4:
            sys.exit("Uso: enviar DESTINO \"texto\"")
        enviar(priv, sys.argv[2], sys.argv[3])
    else:
        recibir(priv)
