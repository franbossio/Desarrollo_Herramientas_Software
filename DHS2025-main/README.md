# Compilador DHS 2025

Compilador para un subconjunto de C hecho con ANTLR 4 y Python.

## Etapas

| Etapa | Archivo | Qué hace |
|---|---|---|
| Léxico | `compilador.g4` (tokens) | Reconoce tokens; los caracteres inválidos se informan como error léxico |
| Sintáctico | `compilador.g4` (reglas), `MiErrorListener.py` | Arma el árbol; errores en castellano (falta `;`, paréntesis, llaves, identificador) |
| Semántico | `Escucha.py`, `Tabla_Simbolos.py` | Tabla de símbolos con contextos; variables y funciones no declaradas o redeclaradas, tipos incompatibles, uso sin inicializar, variables sin usar, cantidad y tipo de argumentos, `return` |
| Código intermedio | `Caminante.py`, `Instruccion.py` | Visitor que genera código de tres direcciones |
| Optimización | `Optimizador.py` | Plegado y propagación de constantes, eliminación de acciones repetidas, simplificación algebraica, temporales redundantes, código inalcanzable, saltos y etiquetas sin uso |

Si hay errores en una etapa, la compilación se detiene ahí.

## Lenguaje

Tipos `int`, `float`, `double`, `char` y `void` (funciones). Declaraciones (`int x = 0, y, z = x;`),
asignaciones, `if/else`, `while`, `for`, bloques, `x++`/`x--`, prototipos, funciones con
parámetros, recursión, llamadas dentro de expresiones, operadores aritméticos, de comparación y
lógicos con precedencia de C, menos unario y comentarios `//` y `/* */`.

## Uso

```bash
# generar el parser (solo si faltan los archivos compilador*.py o cambia la gramática)
cd src/main/python
antlr4 -Dlanguage=Python3 -visitor compilador.g4 -o .
cd ../../..

# compilar un programa
python3 src/main/python/App.py input/ejemplo_correcto.txt
```

El código intermedio y el optimizado se guardan en `output/`.

Ejemplos en `input/`: `ejemplo_correcto.txt`, `acciones_repetidas.txt`, `errores_semanticos.txt`, `errores_sintacticos.txt`.

Requiere `antlr4-python3-runtime` en la misma versión que la herramienta `antlr4` (4.9.2).
