import os
import sys
from antlr4 import FileStream, CommonTokenStream, ParseTreeWalker
from compiladorLexer import compiladorLexer
from compiladorParser import compiladorParser
from Escucha import Escucha
from Caminante import Caminante
from Optimizador import Optimizador
from MiErrorListener import MiErrorListener

# En caso de no poder ejecutar el programa Python por
# problemas de version (error ATNdeserializer), o si faltan
# los archivos compilador*.py, se generan a mano:
#
# Ir a la carpeta donde esta el archivo .g4 y ejecutar
#     antlr4 -Dlanguage=Python3 -visitor compilador.g4 -o .
#
# Uso:  python3 src/main/python/App.py [archivo]

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CARPETA_SALIDA = os.path.join(RAIZ, "output")


def titulo(texto):
    print("\n" + "=" * 60)
    print(f"  {texto}")
    print("=" * 60)


def guardar(nombre, codigo):
    os.makedirs(CARPETA_SALIDA, exist_ok=True)
    ruta = os.path.join(CARPETA_SALIDA, nombre)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(str(i) for i in codigo) + "\n")
    return ruta


def main(argv):
    archivo = os.path.join(RAIZ, "input", "programa.txt")
    if len(argv) > 1:
        archivo = argv[1]
    print(f"Compilando: {archivo}")

    # ---------------- 1. Analisis lexico ----------------
    titulo("ANALISIS LEXICO")
    lexer = compiladorLexer(FileStream(archivo, encoding="utf-8"))
    stream = CommonTokenStream(lexer)
    stream.fill()
    erroresLexicos = 0
    for tok in stream.tokens:
        if tok.type == compiladorLexer.OTRO:
            erroresLexicos += 1
            print(f"Error léxico (línea {tok.line}, columna {tok.column}): "
                  f"carácter inválido '{tok.text}'")
    if erroresLexicos:
        print(f"\nCompilación detenida: {erroresLexicos} error(es) léxico(s).")
        return 1
    print(f"OK - {len(stream.tokens) - 1} tokens reconocidos")

    # ---------------- 2. Analisis sintactico ----------------
    titulo("ANALISIS SINTACTICO")
    parser = compiladorParser(stream)
    parser.removeErrorListeners()          # saca el mensaje en ingles por defecto
    miError = MiErrorListener()
    parser.addErrorListener(miError)
    tree = parser.programa()
    if miError.errores:
        print(f"\nCompilación detenida: {len(miError.errores)} error(es) sintáctico(s).")
        return 1
    print("OK - el programa es sintácticamente correcto")

    # ---------------- 3. Analisis semantico ----------------
    titulo("ANALISIS SEMANTICO")
    escucha = Escucha()
    ParseTreeWalker().walk(escucha, tree)
    print(f"Errores: {len(escucha.errores)}   Advertencias: {len(escucha.advertencias)}")
    if escucha.errores:
        print("\nCompilación detenida por errores semánticos.")
        return 1

    # ---------------- 4. Codigo intermedio ----------------
    titulo("CODIGO DE TRES DIRECCIONES")
    caminante = Caminante(escucha.funciones)
    codigo = caminante.generar(tree)
    for instr in codigo:
        print(instr)
    base = os.path.splitext(os.path.basename(archivo))[0]
    ruta = guardar(f"{base}_codigo_intermedio.txt", codigo)
    print(f"\n({len(codigo)} instrucciones, guardado en {ruta})")

    # ---------------- 5. Optimizacion ----------------
    titulo("CODIGO OPTIMIZADO")
    optimizador = Optimizador(codigo)
    optimizado = optimizador.optimizar()
    for instr in optimizado:
        print(instr)
    ruta = guardar(f"{base}_codigo_optimizado.txt", optimizado)
    print(f"\n({len(codigo)} -> {len(optimizado)} instrucciones, guardado en {ruta})")
    print("Optimizaciones aplicadas:")
    for nombre, cantidad in optimizador.estadisticas.items():
        if cantidad:
            print(f"  - {nombre}: {cantidad}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
