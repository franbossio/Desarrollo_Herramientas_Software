from compiladorParser import compiladorParser
from compiladorListener import compiladorListener
from Tabla_Simbolos import TS, Variable, Funcion


# Jerarquia de tipos numericos: un valor se puede asignar a un tipo
# de rango mayor o igual sin perder informacion (char -> int -> float -> double)
RANGO = {"char": 0, "int": 1, "float": 2, "double": 3}

ARITMETICOS = {"+", "-", "*", "/"}


class Escucha(compiladorListener):
    """
    Analisis semantico. Se recorre el arbol YA construido con un
    ParseTreeWalker, por lo que en cada enter/exit los hijos estan disponibles.

    Los tipos de las expresiones se calculan de abajo hacia arriba
    (atributo sintetizado) y se guardan en self.tipos[ctx].
    """

    def __init__(self):
        super().__init__()
        self.errores = []
        self.advertencias = []
        self.tipos = {}
        self.funcionesActuales = []   # pila: funcion que se esta analizando
        self.tuvoReturn = []          # pila paralela: si la funcion tuvo return
        self.funciones = {}           # nombre -> Funcion (para el generador de codigo)

    # ------------------------------------------------------------------
    #  Utilidades
    # ------------------------------------------------------------------

    @staticmethod
    def linea(donde):
        """Acepta un nodo del arbol, un token o directamente un numero de linea."""
        if isinstance(donde, int):
            return donde
        if hasattr(donde, "start"):
            return donde.start.line
        return donde.line

    def error(self, ctx, mensaje):
        texto = f"Error semántico (línea {self.linea(ctx)}): {mensaje}"
        self.errores.append(texto)
        print(texto)

    def advertencia(self, ctx, mensaje):
        texto = f"Advertencia (línea {self.linea(ctx)}): {mensaje}"
        self.advertencias.append(texto)
        print(texto)

    def info(self, mensaje):
        print(f"  {mensaje}")

    def esCompatible(self, ctx, destino, origen, descripcion):
        """Chequea que un valor de tipo 'origen' se pueda guardar en 'destino'."""
        if origen is None or destino is None:
            return False          # el error ya se informo antes
        if origen == "void":
            self.error(ctx, f"{descripcion}: una función void no devuelve ningún valor")
            return False
        if {origen, destino} <= {"char", "int"}:
            return True           # char e int se convierten libremente, como en C
        if RANGO[origen] > RANGO[destino]:
            self.error(ctx, f"{descripcion}: tipos incompatibles ({destino} ← {origen}), "
                            f"se perdería información")
            return False
        return True

    def tipoBinario(self, ctx, izq, op, der):
        if izq is None or der is None:
            return None
        if izq == "void" or der == "void":
            self.error(ctx, f"una función void no se puede usar en una expresión ('{op}')")
            return None
        if op in ARITMETICOS:
            return izq if RANGO[izq] >= RANGO[der] else der
        if op == "%":
            if izq not in ("int", "char") or der not in ("int", "char"):
                self.error(ctx, f"el operador '%' requiere operandos enteros ({izq} % {der})")
                return None
            return "int"
        # Comparaciones y operadores logicos devuelven int (0 o 1), como en C
        return "int"

    def combinarCola(self, ctx, primero, cola):
        """
        Las reglas de expresiones tienen la forma  X : Y cola ;  cola : OP Y cola | ;
        Recorre la cola combinando los tipos de izquierda a derecha.
        """
        tipo = self.tipos.get(primero)
        while cola.getChildCount() > 0:
            op = cola.getChild(0).getText()
            der = self.tipos.get(cola.getChild(1))
            tipo = self.tipoBinario(ctx, tipo, op, der)
            cola = cola.getChild(2)
        self.tipos[ctx] = tipo

    def verificarCondicion(self, opal):
        if self.tipos.get(opal) == "void":
            self.error(opal, "una función void no se puede usar como condición")

    def cerrarContexto(self, ctx):
        ts = TS.getTablaSimbolo()
        contexto = ts.delContexto()
        for nombre, simbolo in contexto.simbolos.items():
            if isinstance(simbolo, Variable) and not simbolo.getUsado():
                self.advertencia(simbolo.getLinea(),
                                 f"la variable '{nombre}' fue declarada pero nunca usada")
        if contexto.simbolos:
            print(f"\n  Tabla de símbolos al cerrar el contexto:\n{contexto}\n")
        return contexto

    # ------------------------------------------------------------------
    #  Programa
    # ------------------------------------------------------------------

    def enterPrograma(self, ctx: compiladorParser.ProgramaContext):
        TS.reset()
        TS.getTablaSimbolo().addContexto("global")

    def exitPrograma(self, ctx: compiladorParser.ProgramaContext):
        ts = TS.getTablaSimbolo()
        for simbolo in ts.contextoActual().simbolos.values():
            if isinstance(simbolo, Funcion):
                self.funciones[simbolo.getNombre()] = simbolo
                if not simbolo.getDefinida():
                    if simbolo.getUsado():
                        self.error(ctx, f"la función '{simbolo.getNombre()}' se usa pero "
                                        f"nunca se define (solo tiene prototipo)")
                    else:
                        self.advertencia(ctx, f"la función '{simbolo.getNombre()}' tiene "
                                              f"prototipo pero nunca se define")
        self.cerrarContexto(ctx)

    # ------------------------------------------------------------------
    #  Bloques y contextos
    # ------------------------------------------------------------------

    def enterBloque(self, ctx: compiladorParser.BloqueContext):
        # El bloque de una funcion comparte el contexto con sus parametros
        if not isinstance(ctx.parentCtx, compiladorParser.FuncionContext):
            TS.getTablaSimbolo().addContexto(f"bloque línea {ctx.start.line}")

    def exitBloque(self, ctx: compiladorParser.BloqueContext):
        if not isinstance(ctx.parentCtx, compiladorParser.FuncionContext):
            self.cerrarContexto(ctx)

    # ------------------------------------------------------------------
    #  Declaraciones y asignaciones
    # ------------------------------------------------------------------

    def exitInic(self, ctx: compiladorParser.InicContext):
        """
        Cada variable declarada tiene un nodo 'inic' (vacio si no se inicializa).
        Se declara aca y no en exitDeclaracion para respetar el orden:
            int x = 0, y, z = x;    -> cuando se evalua 'z = x', x ya existe
        """
        padre = ctx.parentCtx                      # DeclaracionContext o ListavarContext
        nombre = padre.ID().getText()

        decl = padre
        while not isinstance(decl, compiladorParser.DeclaracionContext):
            decl = decl.parentCtx
        tipo = decl.tipo().getText()

        ts = TS.getTablaSimbolo()
        if ts.buscarSimboloContexto(nombre) is not None:
            self.error(padre, f"'{nombre}' ya fue declarado en este contexto")
            return

        var = Variable(nombre, tipo, padre.ID().getSymbol().line)
        if ctx.opal() is not None:
            self.esCompatible(ctx, tipo, self.tipos.get(ctx.opal()),
                              f"inicialización de '{nombre}'")
            var.setInicializado(True)
        ts.addSimbolo(var)
        self.info(f"Se agregó la variable '{nombre}' de tipo '{tipo}' a la tabla de símbolos")

    def exitAsignacion(self, ctx: compiladorParser.AsignacionContext):
        nombre = ctx.ID().getText()
        simbolo = TS.getTablaSimbolo().buscarSimbolo(nombre)

        if simbolo is None:
            self.error(ctx, f"la variable '{nombre}' no fue declarada")
            return
        if isinstance(simbolo, Funcion):
            self.error(ctx, f"'{nombre}' es una función, no se le puede asignar un valor")
            return

        if self.esCompatible(ctx, simbolo.getTipoDato(), self.tipos.get(ctx.opal()),
                             f"asignación a '{nombre}'"):
            self.info(f"Asignación correcta: '{nombre}' = {ctx.opal().getText()}")
        simbolo.setInicializado(True)

    def exitContador(self, ctx: compiladorParser.ContadorContext):
        # La alternativa 'asignacion' ya se analiza en exitAsignacion
        if ctx.ID() is None:
            return
        nombre = ctx.ID().getText()
        simbolo = TS.getTablaSimbolo().buscarSimbolo(nombre)
        if simbolo is None:
            self.error(ctx, f"la variable '{nombre}' no fue declarada")
        elif isinstance(simbolo, Funcion):
            self.error(ctx, f"'{nombre}' es una función, no se puede incrementar")
        else:
            if not simbolo.getInicializado():
                self.advertencia(ctx, f"la variable '{nombre}' se incrementa sin haber "
                                      f"sido inicializada")
            simbolo.setUsado(True)
            simbolo.setInicializado(True)

    # ------------------------------------------------------------------
    #  Estructuras de control
    # ------------------------------------------------------------------

    def exitIif(self, ctx: compiladorParser.IifContext):
        self.verificarCondicion(ctx.opal())

    def exitIwhile(self, ctx: compiladorParser.IwhileContext):
        self.verificarCondicion(ctx.opal())

    def exitForCond(self, ctx: compiladorParser.ForCondContext):
        if ctx.opal() is not None:
            self.verificarCondicion(ctx.opal())

    # ------------------------------------------------------------------
    #  Funciones
    # ------------------------------------------------------------------

    def obtenerParametros(self, parametros):
        """Devuelve [(tipo, nombre, ctx), ...] recorriendo la lista recursiva."""
        lista = []
        p = parametros.parametro()
        cola = parametros.listaParametros()
        while p is not None:
            lista.append((p.tipo().getText(), p.ID().getText(), p))
            if cola is None or cola.parametro() is None:
                break
            p = cola.parametro()
            cola = cola.listaParametros()
        return lista

    def registrarFuncion(self, ctx, esDefinicion):
        nombre = ctx.ID().getText()
        tipo = ctx.tipoFuncion().getText()
        params = self.obtenerParametros(ctx.parametros())
        tiposParams = [t for t, _, _ in params]

        ts = TS.getTablaSimbolo()
        previo = ts.buscarSimboloContexto(nombre)

        if isinstance(previo, Variable):
            self.error(ctx, f"'{nombre}' ya fue declarado como variable")
            return Funcion(nombre, tipo, tiposParams, ctx.start.line), params

        if isinstance(previo, Funcion):
            if previo.getTipoDato() != tipo or previo.getListaArgs() != tiposParams:
                self.error(ctx, f"la función '{nombre}' no coincide con su declaración "
                                f"previa de la línea {previo.getLinea()}")
            elif esDefinicion and previo.getDefinida():
                self.error(ctx, f"la función '{nombre}' ya fue definida "
                                f"(línea {previo.getLinea()})")
            if esDefinicion:
                previo.setDefinida(True)
                self.info(f"Se definió la función '{nombre}' (declarada en la línea "
                          f"{previo.getLinea()})")
            return previo, params

        f = Funcion(nombre, tipo, tiposParams, ctx.start.line)
        f.setDefinida(esDefinicion)
        ts.addSimbolo(f)
        tipoTexto = "Se definió" if esDefinicion else "Se declaró el prototipo de"
        self.info(f"{tipoTexto} la función '{tipo} {nombre}({', '.join(tiposParams)})'")
        return f, params

    def enterPrototipo(self, ctx: compiladorParser.PrototipoContext):
        self.registrarFuncion(ctx, esDefinicion=False)

    def enterFuncion(self, ctx: compiladorParser.FuncionContext):
        ts = TS.getTablaSimbolo()
        if len(ts.contextos) > 1:
            self.error(ctx, "no se puede definir una función dentro de otro bloque")

        f, params = self.registrarFuncion(ctx, esDefinicion=True)
        self.funcionesActuales.append(f)
        self.tuvoReturn.append(False)

        ts.addContexto(f"función {f.getNombre()}")
        for tipo, nombre, pctx in params:
            if ts.buscarSimboloContexto(nombre) is not None:
                self.error(pctx, f"el parámetro '{nombre}' está repetido")
                continue
            var = Variable(nombre, tipo, pctx.start.line)
            var.setInicializado(True)
            ts.addSimbolo(var)

    def exitFuncion(self, ctx: compiladorParser.FuncionContext):
        f = self.funcionesActuales.pop()
        tuvoReturn = self.tuvoReturn.pop()
        if f.getTipoDato() != "void" and not tuvoReturn:
            self.advertencia(ctx, f"la función '{f.getNombre()}' debería retornar un "
                                  f"valor de tipo {f.getTipoDato()}")
        self.cerrarContexto(ctx.stop)

    def exitRetorno(self, ctx: compiladorParser.RetornoContext):
        if not self.funcionesActuales:
            self.error(ctx, "'return' fuera de una función")
            return
        f = self.funcionesActuales[-1]
        self.tuvoReturn[-1] = True

        if ctx.opal() is not None:
            if f.getTipoDato() == "void":
                self.error(ctx, f"la función void '{f.getNombre()}' no puede retornar un valor")
            else:
                self.esCompatible(ctx, f.getTipoDato(), self.tipos.get(ctx.opal()),
                                  f"return de '{f.getNombre()}'")
        elif f.getTipoDato() != "void":
            self.error(ctx, f"la función '{f.getNombre()}' debe retornar un valor "
                            f"de tipo {f.getTipoDato()}")

    def exitLlamada(self, ctx: compiladorParser.LlamadaContext):
        nombre = ctx.ID().getText()
        simbolo = TS.getTablaSimbolo().buscarSimbolo(nombre)
        self.tipos[ctx] = None

        if simbolo is None:
            self.error(ctx, f"la función '{nombre}' no fue declarada")
            return
        if not isinstance(simbolo, Funcion):
            self.error(ctx, f"'{nombre}' no es una función")
            return

        simbolo.setUsado(True)
        argumentos = self.obtenerArgumentos(ctx.argumentos())
        esperados = simbolo.getListaArgs()

        if len(argumentos) != len(esperados):
            self.error(ctx, f"la función '{nombre}' espera {len(esperados)} argumento(s) "
                            f"y recibió {len(argumentos)}")
        else:
            for i, (arg, tipo) in enumerate(zip(argumentos, esperados), start=1):
                self.esCompatible(arg, tipo, self.tipos.get(arg),
                                  f"argumento {i} de '{nombre}'")

        self.tipos[ctx] = simbolo.getTipoDato()

    @staticmethod
    def obtenerArgumentos(argumentos):
        lista = []
        if argumentos.opal() is None:
            return lista
        lista.append(argumentos.opal())
        cola = argumentos.listaArgumentos()
        while cola is not None and cola.opal() is not None:
            lista.append(cola.opal())
            cola = cola.listaArgumentos()
        return lista

    # ------------------------------------------------------------------
    #  Expresiones (tipos sintetizados)
    # ------------------------------------------------------------------

    def exitFactor(self, ctx: compiladorParser.FactorContext):
        if ctx.NUMERO() is not None:
            self.tipos[ctx] = "float" if "." in ctx.getText() else "int"
        elif ctx.CHAR_LITERAL() is not None:
            self.tipos[ctx] = "char"
        elif ctx.llamada() is not None:
            self.tipos[ctx] = self.tipos.get(ctx.llamada())
        elif ctx.ID() is not None:
            nombre = ctx.ID().getText()
            simbolo = TS.getTablaSimbolo().buscarSimbolo(nombre)
            if simbolo is None:
                self.error(ctx, f"el identificador '{nombre}' no fue declarado")
                self.tipos[ctx] = None
            elif isinstance(simbolo, Funcion):
                self.error(ctx, f"'{nombre}' es una función, falta llamarla con ( )")
                self.tipos[ctx] = None
            else:
                if not simbolo.getInicializado():
                    self.advertencia(ctx, f"la variable '{nombre}' se usa sin haber "
                                          f"sido inicializada")
                simbolo.setUsado(True)
                self.tipos[ctx] = simbolo.getTipoDato()
        elif ctx.opal() is not None:
            self.tipos[ctx] = self.tipos.get(ctx.opal())
        else:
            # NOT factor  |  RESTA factor
            interno = self.tipos.get(ctx.factor())
            if interno == "void":
                self.error(ctx, "una función void no se puede usar en una expresión")
                interno = None
            if ctx.NOT() is not None and interno is not None:
                interno = "int"
            self.tipos[ctx] = interno

    def exitTerm(self, ctx):
        self.combinarCola(ctx, ctx.factor(), ctx.t())

    def exitExpresion(self, ctx):
        self.combinarCola(ctx, ctx.term(), ctx.e())

    def exitComparacion(self, ctx):
        self.combinarCola(ctx, ctx.expresion(), ctx.comp())

    def exitIgualdad(self, ctx):
        self.combinarCola(ctx, ctx.comparacion(), ctx.ig())

    def exitOpland(self, ctx):
        self.combinarCola(ctx, ctx.igualdad(), ctx.land())

    def exitOplor(self, ctx):
        self.combinarCola(ctx, ctx.opland(), ctx.lor())

    def exitOpal(self, ctx):
        self.tipos[ctx] = self.tipos.get(ctx.oplor())
