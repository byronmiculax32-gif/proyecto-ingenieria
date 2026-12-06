"""API REST: guarda claves públicas y reenvía paquetes cifrados. Nunca ve texto plano."""
import os
import re
import threading
from flask import Flask, jsonify, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024  # 1 MB máximo por petición

NODO_OK = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
CAMPOS = ("origen", "destino", "clave_cifrada", "nonce", "mensaje_cifrado", "firma")

_lock = threading.Lock()
claves = {}      # nodo -> clave pública PEM
mensajes = {}    # nodo destino -> lista de paquetes


@app.post("/api/claves")
def registrar_clave():
    d = request.get_json(silent=True) or {}
    nodo, pem = d.get("nodo", ""), d.get("clave_publica", "")
    if not NODO_OK.match(str(nodo)) or "BEGIN PUBLIC KEY" not in str(pem):
        return jsonify(error="nodo o clave_publica inválidos"), 400
    with _lock:
        claves[nodo] = pem
    return jsonify(ok=True, nodo=nodo), 201


@app.get("/api/claves/<nodo>")
def obtener_clave(nodo):
    with _lock:
        pem = claves.get(nodo)
    if pem is None:
        return jsonify(error="nodo no registrado"), 404
    return jsonify(nodo=nodo, clave_publica=pem)


@app.post("/api/mensajes")
def enviar():
    d = request.get_json(silent=True) or {}
    if not all(isinstance(d.get(c), str) and d.get(c) for c in CAMPOS):
        return jsonify(error="paquete incompleto"), 400
    if not NODO_OK.match(d["destino"]) or not NODO_OK.match(d["origen"]):
        return jsonify(error="origen o destino inválidos"), 400
    paquete = {c: d[c] for c in CAMPOS}
    with _lock:
        mensajes.setdefault(d["destino"], []).append(paquete)
    return jsonify(ok=True), 201


@app.get("/api/mensajes/<nodo>")
def recibir(nodo):
    with _lock:
        lista = mensajes.pop(nodo, [])  # se entregan una sola vez
    return jsonify(nodo=nodo, mensajes=lista)


if __name__ == "__main__":
    cert = os.environ.get("CERT", "/certs/servidor.crt")
    key = os.environ.get("KEY", "/certs/servidor.key")
    port = int(os.environ.get("PORT", "443"))
    app.run(host="0.0.0.0", port=port, ssl_context=(cert, key))
