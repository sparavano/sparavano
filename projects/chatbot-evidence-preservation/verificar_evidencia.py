"""
verificar_evidencia.py

Dos comprobaciones simples sobre una exportación de conversaciones con una IA:

  1) hash   -> calcula la huella SHA-256 de un archivo.
  2) buscar -> busca una frase dentro del archivo conversations.json
               que viene en el zip de la exportación.

Uso:
  python verificar_evidencia.py hash conversations-000.zip
  python verificar_evidencia.py buscar conversations-000.zip "frase a buscar"

Solo usa la biblioteca estándar de Python. No modifica ningún archivo.
Ejercicio académico: usar únicamente con datos propios.
"""

import hashlib
import json
import sys
import zipfile


def calcular_hash(ruta):
    """Devuelve el SHA-256 del archivo, leyéndolo de a partes."""
    huella = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        while True:
            parte = archivo.read(65536)
            if not parte:
                break
            huella.update(parte)
    return huella.hexdigest()


def juntar_textos(dato, textos):
    """Recorre el JSON y guarda en la lista todos los textos que encuentra."""
    if isinstance(dato, str):
        textos.append(dato)
    elif isinstance(dato, list):
        for elemento in dato:
            juntar_textos(elemento, textos)
    elif isinstance(dato, dict):
        for valor in dato.values():
            juntar_textos(valor, textos)


def buscar_frase(ruta_zip, frase):
    """Cuenta en cuántos textos de cada conversación aparece la frase."""
    with zipfile.ZipFile(ruta_zip) as comprimido:
        contenido = comprimido.read("conversations.json")

    # Importante: hay que interpretar el JSON antes de buscar.
    # En el archivo crudo, caracteres como la raya "–" están escritos
    # como \u2013, y una búsqueda directa no los encuentra.
    conversaciones = json.loads(contenido)

    resultados = []
    for conversacion in conversaciones:
        textos = []
        juntar_textos(conversacion, textos)
        veces = 0
        for texto in textos:
            if frase in texto:
                veces = veces + 1
        if veces > 0:
            resultados.append((conversacion.get("name", "(sin título)"), veces))
    return resultados


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "hash":
        print("SHA-256:", calcular_hash(sys.argv[2]))
    elif len(sys.argv) == 4 and sys.argv[1] == "buscar":
        ruta_zip = sys.argv[2]
        frase = sys.argv[3]
        print("SHA-256 del archivo revisado:", calcular_hash(ruta_zip))
        resultados = buscar_frase(ruta_zip, frase)
        if len(resultados) == 0:
            print("La frase NO figura en la exportación.")
        else:
            for nombre, veces in resultados:
                print("La frase figura en:", nombre, "- campos de texto:", veces)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
