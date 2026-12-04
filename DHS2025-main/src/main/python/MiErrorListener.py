from antlr4.error.ErrorListener import ErrorListener

TIPOS = {"int", "double", "float", "char", "void"}
FIN_INSTRUCCION = {";", "{", "}"}


class MiErrorListener(ErrorListener):
    """Traduce los mensajes de ANTLR a mensajes mas claros en castellano."""

    def __init__(self):
        super(MiErrorListener, self).__init__()
        self.errores = []

    @staticmethod
    def tokenAnterior(recognizer, token):
        """Token anterior al que provoco el error (o None)."""
        try:
            if token is not None and token.tokenIndex > 0:
                return recognizer.getTokenStream().get(token.tokenIndex - 1)
        except Exception:
            pass
        return None

    @staticmethod
    def balanceParentesis(recognizer, token):
        """
        Cuenta '(' - ')' desde el comienzo de la instruccion actual
        (ultimo ';', '{' o '}') hasta el token del error inclusive.
        > 0 : falta ')'      < 0 : sobra ')'
        """
        try:
            stream = recognizer.getTokenStream()
            k = token.tokenIndex
            balance = 0
            while k >= 0:
                texto = stream.get(k).text
                if texto in FIN_INSTRUCCION and k != token.tokenIndex:
                    break
                if texto == "(":
                    balance += 1
                elif texto == ")":
                    balance -= 1
                k -= 1
            return balance
        except Exception:
            return 0

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        texto = offendingSymbol.text if offendingSymbol is not None else ""
        anterior = self.tokenAnterior(recognizer, offendingSymbol)
        lineaAnterior = anterior.line if anterior is not None else line

        if "missing ';'" in msg or "expecting ';'" in msg:
            # ANTLR marca el token SIGUIENTE, que suele estar en la otra linea
            linea, detalle = lineaAnterior, "Falta un punto y coma ';' al final de la instrucción"
        elif "missing '}'" in msg or (texto == "<EOF>" and "'}'" in msg):
            linea, detalle = line, "Falta una llave de cierre '}'"
        elif "extraneous input '}'" in msg:
            linea, detalle = line, "Sobra una llave de cierre '}' (o falta una de apertura '{')"
        elif "missing ')'" in msg or "expecting ')'" in msg:
            linea, detalle = line, "Falta un paréntesis de cierre ')'"
        elif "missing '('" in msg or "expecting '('" in msg:
            linea, detalle = line, "Falta un paréntesis de apertura '('"
        else:
            balance = self.balanceParentesis(recognizer, offendingSymbol)
            if balance > 0:
                linea, detalle = line, "Falta un paréntesis de cierre ')'"
            elif balance < 0:
                linea, detalle = line, "Sobra un paréntesis de cierre ')' (o falta uno de apertura '(')"
            elif "missing ID" in msg or (anterior is not None and anterior.text in TIPOS):
                linea, detalle = line, (f"Se esperaba un identificador después de "
                                        f"'{anterior.text if anterior else ''}' y se encontró '{texto}'")
            elif anterior is not None and line > lineaAnterior:
                linea, detalle = lineaAnterior, "Falta un punto y coma ';' al final de la instrucción"
            elif "no viable alternative" in msg or "mismatched input" in msg \
                    or "extraneous input" in msg:
                linea, detalle = line, f"Instrucción mal formada cerca de '{texto}'"
            else:
                linea, detalle = line, f"{msg} (columna {column})"

        mensaje = f"Error sintáctico (línea {linea}): {detalle}"
        if self.errores and self.errores[-1] == mensaje:
            return            # el mismo error informado en cascada por la recuperacion
        self.errores.append(mensaje)
        print(mensaje)
