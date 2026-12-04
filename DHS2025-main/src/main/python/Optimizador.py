import re
from Instruccion import Instr

RE_CONSTANTE = re.compile(r"^-?\d+(\.\d+)?$")
RE_TEMPORAL = re.compile(r"^t\d+$")


def esConstante(x):
    return isinstance(x, str) and RE_CONSTANTE.match(x) is not None


def esTemporal(x):
    return isinstance(x, str) and RE_TEMPORAL.match(x) is not None


def valor(x):
    return float(x) if "." in x else int(x)


def formatear(v):
    if isinstance(v, float):
        return repr(v)
    return str(v)


def dividirEnteros(a, b):
    """Division entera como en C (trunca hacia cero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


class Optimizador:
    """
    Optimizaciones sobre el codigo de tres direcciones. Se aplican todas
    en un ciclo hasta que el codigo deja de cambiar (punto fijo):

      1. Plegado de constantes            t0 = 2 * 3          -> t0 = 6
      2. Simplificacion algebraica        x = y * 1           -> x = y
      3. Propagacion de constantes        x = 5 ; y = x + 1   -> y = 5 + 1
         (de variables, dentro de un bloque basico; de temporales, en todo el codigo)
      4. Eliminacion de acciones repetidas (subexpresiones comunes), dentro de un bloque basico
                                          t0 = b * b ; ... ; t8 = b * b  -> t8 = t0
      5. Eliminacion de temporales        t2 = t1 - 2 ; x = t2 -> x = t1 - 2
      6. Saltos con condicion constante   ifnot 1 jmp L0      -> (se borra)
      7. Codigo inalcanzable              lo que sigue a un jmp hasta la proxima etiqueta
      8. Saltos innecesarios              jmp L0 ; label L0   -> label L0
      9. Etiquetas sin referencias, temporales que nunca se usan y copias x = x
    """

    def __init__(self, codigo):
        self.codigo = [i.copia() for i in codigo]
        self.estadisticas = {
            "plegado de constantes": 0,
            "simplificación algebraica": 0,
            "propagación de constantes": 0,
            "eliminación de acciones repetidas": 0,
            "eliminación de temporales redundantes": 0,
            "saltos con condición constante": 0,
            "código inalcanzable eliminado": 0,
            "saltos innecesarios eliminados": 0,
            "etiquetas sin uso eliminadas": 0,
            "temporales sin uso eliminados": 0,
            "copias triviales eliminadas (x = x)": 0,
        }

    def optimizar(self):
        pasadas = [
            self.plegarConstantes,
            self.propagarConstantesTemporales,
            self.propagarConstantesBloque,
            self.eliminarAccionesRepetidas,
            self.eliminarTemporalesRedundantes,
            self.saltosConstantes,
            self.eliminarCodigoInalcanzable,
            self.eliminarSaltosInnecesarios,
            self.eliminarEtiquetasSinUso,
            self.eliminarTemporalesSinUso,
            self.eliminarCopiasTriviales,
        ]
        cambio = True
        while cambio:
            antes = [str(i) for i in self.codigo]
            for pasada in pasadas:
                pasada()
            cambio = [str(i) for i in self.codigo] != antes
        return self.codigo

    # ------------------------------------------------------------------
    #  1 y 2. Plegado de constantes y simplificacion algebraica
    # ------------------------------------------------------------------

    def calcular(self, a, op, b):
        """Devuelve el resultado como texto, o None si no se puede calcular."""
        x, y = valor(a), valor(b)
        enteros = isinstance(x, int) and isinstance(y, int)
        if op == "+":
            r = x + y
        elif op == "-":
            r = x - y
        elif op == "*":
            r = x * y
        elif op == "/":
            if y == 0:
                return None            # division por cero: se deja para ejecucion
            r = dividirEnteros(x, y) if enteros else x / y
        elif op == "%":
            if y == 0 or not enteros:
                return None
            r = x - y * dividirEnteros(x, y)
        elif op == "<":
            r = int(x < y)
        elif op == ">":
            r = int(x > y)
        elif op == "<=":
            r = int(x <= y)
        elif op == ">=":
            r = int(x >= y)
        elif op == "==":
            r = int(x == y)
        elif op == "!=":
            r = int(x != y)
        elif op == "&&":
            r = int(bool(x) and bool(y))
        elif op == "||":
            r = int(bool(x) or bool(y))
        else:
            return None
        return formatear(r)

    def simplificar(self, a, op, b):
        """Identidades algebraicas. Devuelve el operando resultante o None."""
        def es(x, n):
            return esConstante(x) and valor(x) == n

        if op == "+":
            if es(b, 0): return a
            if es(a, 0): return b
        elif op == "-":
            if es(b, 0): return a
        elif op == "*":
            if es(b, 1): return a
            if es(a, 1): return b
            if es(a, 0) or es(b, 0): return "0"
        elif op == "/":
            if es(b, 1): return a
        return None

    def plegarConstantes(self):
        for i in self.codigo:
            if i.tipo == "asig" and i.op is not None:
                if esConstante(i.a) and esConstante(i.b):
                    r = self.calcular(i.a, i.op, i.b)
                    if r is not None:
                        i.a, i.op, i.b = r, None, None
                        self.estadisticas["plegado de constantes"] += 1
                        continue
                r = self.simplificar(i.a, i.op, i.b)
                if r is not None:
                    i.a, i.op, i.b = r, None, None
                    self.estadisticas["simplificación algebraica"] += 1
            elif i.tipo == "unario" and esConstante(i.a):
                v = valor(i.a)
                r = formatear(-v) if i.op == "-" else str(int(not v))
                self.codigo[self.codigo.index(i)] = Instr.asig(i.dst, r)
                self.estadisticas["plegado de constantes"] += 1

    # ------------------------------------------------------------------
    #  3. Propagacion de constantes
    # ------------------------------------------------------------------

    def propagarConstantesTemporales(self):
        """
        Cada temporal se asigna una sola vez, entonces si  t = constante
        (o t = otro temporal) se puede reemplazar t en todo el codigo.
        """
        for i in list(self.codigo):
            if (i.esCopia() and esTemporal(i.dst)
                    and (esConstante(i.a) or esTemporal(i.a))):
                for j in self.codigo:
                    if j is not i and i.dst in j.usos():
                        j.reemplazarUso(i.dst, i.a)
                        self.estadisticas["propagación de constantes"] += 1
                self.codigo.remove(i)

    def propagarConstantesBloque(self):
        """
        Dentro de un bloque basico (sin etiquetas ni saltos en el medio), si
        x = constante, los usos siguientes de x se reemplazan por la constante.
        Al llegar a una etiqueta o salto se olvida todo (podria venir de otro camino
        o una funcion podria cambiar la variable).
        """
        conocidas = {}
        for i in self.codigo:
            if i.tipo == "label":
                conocidas = {}
                continue
            for usado in i.usos():
                if usado in conocidas and i.tipo != "jmp":
                    i.reemplazarUso(usado, conocidas[usado])
                    self.estadisticas["propagación de constantes"] += 1
            definida = i.definicion()
            if definida is not None:
                conocidas.pop(definida, None)
                if i.esCopia() and esConstante(i.a) and not esTemporal(definida):
                    conocidas[definida] = i.a
            if i.tipo in ("jmp", "if", "ifnot"):
                conocidas = {}

    # ------------------------------------------------------------------
    #  4. Eliminacion de acciones repetidas (subexpresiones comunes)
    # ------------------------------------------------------------------

    CONMUTATIVOS = {"+", "*", "==", "!=", "&&", "||"}

    def clave(self, i):
        """Identifica la operacion que calcula una instruccion (o None si no es una)."""
        if i.tipo == "asig" and i.op is not None:
            a, b = i.a, i.b
            if i.op in self.CONMUTATIVOS and b < a:
                a, b = b, a            # a * b es lo mismo que b * a
            return (i.op, a, b)
        if i.tipo == "unario":
            return (i.op, i.a)
        return None

    def eliminarAccionesRepetidas(self):
        """
        Dentro de un bloque basico, si una operacion ya se calculo y ni sus
        operandos ni la variable donde quedo el resultado cambiaron desde
        entonces, no se vuelve a calcular: se copia el resultado anterior.

            t0 = b * b                  t0 = b * b
            t1 = 4 * a                  t1 = 4 * a
            ...               ->        ...
            t8 = b * b                  t8 = t0
            t9 = 4 * a                  t9 = t1

        Al llegar a una etiqueta o un salto se olvida todo, porque se puede
        llegar desde otro camino (o una funcion llamada podria cambiar valores).
        """
        disponibles = {}               # clave de la operacion -> donde quedo el resultado
        for k, i in enumerate(self.codigo):
            if i.tipo == "label" or i.tipo in ("jmp", "if", "ifnot"):
                disponibles = {}
                continue

            c = self.clave(i)
            if c is not None and c in disponibles:
                self.codigo[k] = i = Instr.asig(i.dst, disponibles[c])
                self.estadisticas["eliminación de acciones repetidas"] += 1
                c = None

            definida = i.definicion()
            if definida is not None:
                # todo lo que dependia del valor viejo de 'definida' deja de valer
                disponibles = {clave: donde for clave, donde in disponibles.items()
                               if donde != definida and definida not in clave[1:]}
                if c is not None and definida not in c[1:]:
                    disponibles[c] = definida

    # ------------------------------------------------------------------
    #  5. Eliminacion de temporales redundantes
    # ------------------------------------------------------------------

    def contarUsos(self):
        usos = {}
        for i in self.codigo:
            for u in i.usos():
                usos[u] = usos.get(u, 0) + 1
        return usos

    def eliminarTemporalesRedundantes(self):
        """t = <algo> ; x = t   (t se usa una sola vez)  ->  x = <algo>"""
        usos = self.contarUsos()
        k = 0
        while k < len(self.codigo) - 1:
            actual, siguiente = self.codigo[k], self.codigo[k + 1]
            t = actual.definicion()
            if (t is not None and esTemporal(t) and siguiente.esCopia()
                    and siguiente.a == t and usos.get(t, 0) == 1):
                actual.dst = siguiente.dst
                del self.codigo[k + 1]
                self.estadisticas["eliminación de temporales redundantes"] += 1
            else:
                k += 1

    # ------------------------------------------------------------------
    #  6 a 9. Saltos, codigo muerto y etiquetas
    # ------------------------------------------------------------------

    def saltosConstantes(self):
        nuevo = []
        for i in self.codigo:
            if i.tipo in ("if", "ifnot") and esConstante(i.a):
                verdadero = valor(i.a) != 0
                salta = verdadero if i.tipo == "if" else not verdadero
                if salta:
                    nuevo.append(Instr.jmp(i.etiqueta))
                self.estadisticas["saltos con condición constante"] += 1
            else:
                nuevo.append(i)
        self.codigo = nuevo

    def eliminarCodigoInalcanzable(self):
        nuevo = []
        inalcanzable = False
        for i in self.codigo:
            if i.tipo == "label":
                inalcanzable = False
            if inalcanzable:
                self.estadisticas["código inalcanzable eliminado"] += 1
                continue
            nuevo.append(i)
            if i.tipo == "jmp":
                inalcanzable = True
        self.codigo = nuevo

    def eliminarSaltosInnecesarios(self):
        nuevo = []
        for k, i in enumerate(self.codigo):
            if i.tipo == "jmp":
                # salta a una etiqueta que esta inmediatamente despues (puede haber
                # otras etiquetas en el medio)
                j = k + 1
                while j < len(self.codigo) and self.codigo[j].tipo == "label":
                    if self.codigo[j].etiqueta == i.etiqueta:
                        break
                    j += 1
                if j < len(self.codigo) and self.codigo[j].tipo == "label" \
                        and self.codigo[j].etiqueta == i.etiqueta:
                    self.estadisticas["saltos innecesarios eliminados"] += 1
                    continue
            nuevo.append(i)
        self.codigo = nuevo

    def eliminarEtiquetasSinUso(self):
        referenciadas = set()
        for i in self.codigo:
            if i.tipo in ("jmp", "if", "ifnot"):
                referenciadas.add(i.etiqueta)
            elif i.tipo == "push":
                referenciadas.add(i.a)          # push L0 = direccion de retorno
        nuevo = []
        for i in self.codigo:
            if i.tipo == "label" and i.etiqueta not in referenciadas:
                self.estadisticas["etiquetas sin uso eliminadas"] += 1
                continue
            nuevo.append(i)
        self.codigo = nuevo

    def eliminarTemporalesSinUso(self):
        # Los 'pop' no se borran nunca: sacarlos desbalancearia la pila
        usos = self.contarUsos()
        nuevo = []
        for i in self.codigo:
            if i.tipo in ("asig", "unario") and esTemporal(i.dst) and usos.get(i.dst, 0) == 0:
                self.estadisticas["temporales sin uso eliminados"] += 1
                continue
            nuevo.append(i)
        self.codigo = nuevo

    def eliminarCopiasTriviales(self):
        nuevo = []
        for i in self.codigo:
            if i.esCopia() and i.dst == i.a:
                self.estadisticas["copias triviales eliminadas (x = x)"] += 1
                continue
            nuevo.append(i)
        self.codigo = nuevo
