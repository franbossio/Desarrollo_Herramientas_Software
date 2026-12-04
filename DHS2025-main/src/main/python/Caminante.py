from compiladorVisitor import compiladorVisitor
from compiladorParser import compiladorParser
from Instruccion import Instr
from Optimizador import esTemporal


class Caminante(compiladorVisitor):
    """
    Generador de codigo de tres direcciones (Visitor).

    - Las expresiones devuelven el operando donde quedo su resultado
      (una variable, una constante o un temporal t0, t1, ...).
    - Las instrucciones emiten codigo y no devuelven nada.

    Recursion: como las variables de una funcion no tienen un lugar propio por
    cada llamada, en las llamadas que pueden volver a la funcion actual
    (directa o indirectamente) se guardan en la pila las variables locales,
    la direccion de retorno y los temporales pendientes, y se restauran despues.

    Convencion de llamadas a funcion (segun el apunte):
        x = f(y, z);            int f(int y, int z) { return y + z; }

        push y                  label f
        push z                  pop t0      <- direccion de retorno
        push L0                 pop z
        jmp f                   pop y
        label L0                t1 = y + z
        pop x                   push t1
                                jmp t0
    """

    def __init__(self, funciones=None):
        super().__init__()
        self.funciones = funciones or {}     # nombre -> Funcion (de la tabla de simbolos)
        self.codigoPrincipal = []
        self.codigoFunciones = []
        self.destino = self.codigoPrincipal
        self.nTemp = 0
        self.nEtiqueta = 0
        self.retorno = []                    # pila: temporal con la direccion de retorno
        self.funcionActual = None
        self.localesFuncion = []             # variables (ya renombradas) de la funcion actual
        self.pendientes = []                 # operandos calculados que todavia no se usaron
        self.alcanzables = {}                # funcion -> funciones a las que puede llegar

        # Como en tres direcciones todas las variables son "globales", las variables
        # que tienen el mismo nombre en contextos distintos se renombran (x, x_1, ...)
        self.ambitos = [{}]
        self.nombresUsados = set(self.funciones.keys())

    # ------------------------------------------------------------------
    #  Funciones auxiliares (generadores de temporales y etiquetas)
    # ------------------------------------------------------------------

    def nuevoTemp(self):
        t = f"t{self.nTemp}"
        self.nTemp += 1
        return t

    def nuevaEtiqueta(self):
        l = f"L{self.nEtiqueta}"
        self.nEtiqueta += 1
        return l

    def emitir(self, instr):
        self.destino.append(instr)

    def abrirAmbito(self):
        self.ambitos.append({})

    def cerrarAmbito(self):
        self.ambitos.pop()

    def declarar(self, nombre):
        unico = nombre
        k = 1
        while unico in self.nombresUsados:
            unico = f"{nombre}_{k}"
            k += 1
        self.nombresUsados.add(unico)
        self.ambitos[-1][nombre] = unico
        if self.funcionActual is not None:
            self.localesFuncion.append(unico)
        return unico

    def resolver(self, nombre):
        for ambito in reversed(self.ambitos):
            if nombre in ambito:
                return ambito[nombre]
        return nombre

    def calcularGrafoLlamadas(self, tree):
        """Para cada funcion, el conjunto de funciones que puede llegar a llamar."""
        llama = {}

        def recorrer(nodo, funcion):
            if isinstance(nodo, compiladorParser.FuncionContext):
                funcion = nodo.ID().getText()
                llama.setdefault(funcion, set())
            elif isinstance(nodo, compiladorParser.LlamadaContext) and funcion is not None:
                llama[funcion].add(nodo.ID().getText())
            for i in range(nodo.getChildCount()):
                hijo = nodo.getChild(i)
                if hasattr(hijo, "getChildCount"):
                    recorrer(hijo, funcion)

        recorrer(tree, None)
        for inicio in llama:
            visitadas, pendientes = set(), [inicio]
            while pendientes:
                f = pendientes.pop()
                for g in llama.get(f, ()):
                    if g not in visitadas:
                        visitadas.add(g)
                        pendientes.append(g)
            self.alcanzables[inicio] = visitadas

    def puedeVolver(self, llamada):
        """True si llamar a 'llamada' puede terminar ejecutando la funcion actual."""
        if self.funcionActual is None:
            return False
        return (llamada == self.funcionActual
                or self.funcionActual in self.alcanzables.get(llamada, ()))

    # ------------------------------------------------------------------
    #  Punto de entrada
    # ------------------------------------------------------------------

    def generar(self, tree):
        self.calcularGrafoLlamadas(tree)
        self.visit(tree)
        codigo = list(self.codigoPrincipal)

        # Si hay una funcion main, el programa la llama al final del codigo global
        if "main" in self.funciones and self.funciones["main"].getDefinida():
            self.destino = codigo
            self.llamada("main", [], self.funciones["main"].getTipoDato() != "void")

        if self.codigoFunciones:
            codigo.append(Instr.jmp("fin"))
            codigo.extend(self.codigoFunciones)
            codigo.append(Instr.label("fin"))
        return codigo

    # ------------------------------------------------------------------
    #  Instrucciones
    # ------------------------------------------------------------------

    def visitInstruccion(self, ctx: compiladorParser.InstruccionContext):
        if ctx.llamada() is not None:
            # llamada usada como instruccion: el resultado se descarta
            self.visitLlamada(ctx.llamada())
        else:
            self.visitChildren(ctx)

    def visitBloque(self, ctx: compiladorParser.BloqueContext):
        self.abrirAmbito()
        self.visit(ctx.instrucciones())
        self.cerrarAmbito()

    def visitDeclaracion(self, ctx: compiladorParser.DeclaracionContext):
        pares = [(ctx.ID(), ctx.inic())]
        lv = ctx.listavar()
        while lv is not None and lv.ID() is not None:
            pares.append((lv.ID(), lv.inic()))
            lv = lv.listavar()

        for idNodo, inic in pares:
            valor = None
            if inic.opal() is not None:
                valor = self.visit(inic.opal())        # se evalua antes de declarar
            nombre = self.declarar(idNodo.getText())
            if valor is not None:
                self.emitir(Instr.asig(nombre, valor))

    def visitAsignacion(self, ctx: compiladorParser.AsignacionContext):
        valor = self.visit(ctx.opal())
        self.emitir(Instr.asig(self.resolver(ctx.ID().getText()), valor))

    def visitContador(self, ctx: compiladorParser.ContadorContext):
        if ctx.asignacion() is not None:
            self.visit(ctx.asignacion())
        elif ctx.ID() is not None:
            x = self.resolver(ctx.ID().getText())
            op = "+" if ctx.CONTADOR() is not None else "-"
            self.emitir(Instr.asig(x, x, op, "1"))

    def visitIif(self, ctx: compiladorParser.IifContext):
        cond = self.visit(ctx.opal())
        lFalso = self.nuevaEtiqueta()
        self.emitir(Instr.sino(cond, lFalso))
        self.visit(ctx.instruccion())

        if ctx.ielse().ELSE() is not None:
            lFin = self.nuevaEtiqueta()
            self.emitir(Instr.jmp(lFin))
            self.emitir(Instr.label(lFalso))
            self.visit(ctx.ielse().instruccion())
            self.emitir(Instr.label(lFin))
        else:
            self.emitir(Instr.label(lFalso))

    def visitIwhile(self, ctx: compiladorParser.IwhileContext):
        lInicio = self.nuevaEtiqueta()
        lFin = self.nuevaEtiqueta()
        self.emitir(Instr.label(lInicio))
        cond = self.visit(ctx.opal())
        self.emitir(Instr.sino(cond, lFin))
        self.visit(ctx.instruccion())
        self.emitir(Instr.jmp(lInicio))
        self.emitir(Instr.label(lFin))

    def visitIfor(self, ctx: compiladorParser.IforContext):
        self.visit(ctx.forInic())
        lInicio = self.nuevaEtiqueta()
        lFin = self.nuevaEtiqueta()
        self.emitir(Instr.label(lInicio))
        if ctx.forCond().opal() is not None:
            cond = self.visit(ctx.forCond().opal())
            self.emitir(Instr.sino(cond, lFin))
        self.visit(ctx.instruccion())
        self.visit(ctx.contador())
        self.emitir(Instr.jmp(lInicio))
        self.emitir(Instr.label(lFin))

    # ------------------------------------------------------------------
    #  Funciones
    # ------------------------------------------------------------------

    def visitPrototipo(self, ctx: compiladorParser.PrototipoContext):
        pass        # un prototipo no genera codigo

    def visitFuncion(self, ctx: compiladorParser.FuncionContext):
        nombre = ctx.ID().getText()
        tipo = ctx.tipoFuncion().getText()
        anterior = self.destino
        self.destino = self.codigoFunciones
        self.funcionActual = nombre
        self.localesFuncion = []
        self.abrirAmbito()

        self.emitir(Instr.label(nombre))
        ret = self.nuevoTemp()
        self.emitir(Instr.pop(ret))

        # los argumentos se apilaron en orden, se desapilan al reves
        params = []
        p, cola = ctx.parametros().parametro(), ctx.parametros().listaParametros()
        while p is not None:
            params.append(self.declarar(p.ID().getText()))
            if cola is None or cola.parametro() is None:
                break
            p, cola = cola.parametro(), cola.listaParametros()
        for param in reversed(params):
            self.emitir(Instr.pop(param))

        self.retorno.append(ret)
        self.visit(ctx.bloque().instrucciones())    # mismo ambito que los parametros
        self.retorno.pop()

        # retorno implicito al final (si el codigo es inalcanzable, el optimizador lo borra)
        if tipo != "void":
            self.emitir(Instr.push("0"))
        self.emitir(Instr.jmp(ret))

        self.cerrarAmbito()
        self.destino = anterior
        self.funcionActual = None

    def visitRetorno(self, ctx: compiladorParser.RetornoContext):
        if ctx.opal() is not None:
            valor = self.visit(ctx.opal())
            self.emitir(Instr.push(valor))
        self.emitir(Instr.jmp(self.retorno[-1]))

    def visitLlamada(self, ctx: compiladorParser.LlamadaContext):
        nombre = ctx.ID().getText()
        args = []
        a = ctx.argumentos()
        if a.opal() is not None:
            args.append(a.opal())
            cola = a.listaArgumentos()
            while cola is not None and cola.opal() is not None:
                args.append(cola.opal())
                cola = cola.listaArgumentos()

        # primero se evaluan todos los argumentos y despues se apilan,
        # asi una llamada anidada f(g(x), y) no mezcla la pila
        valores = []
        for arg in args:
            valores.append(self.visit(arg))
            self.pendientes.append(valores[-1])
        for _ in valores:
            self.pendientes.pop()
        funcion = self.funciones.get(nombre)
        devuelveValor = funcion is not None and funcion.getTipoDato() != "void"
        return self.llamada(nombre, valores, devuelveValor)

    def llamada(self, nombre, valores, devuelveValor):
        guardar = []
        if self.puedeVolver(nombre):
            vistos = set()
            for v in self.localesFuncion + [self.retorno[-1]] + \
                    [p for p in self.pendientes if esTemporal(p)]:
                if v not in vistos:
                    vistos.add(v)
                    guardar.append(v)
        for v in guardar:
            self.emitir(Instr.push(v))

        for v in valores:
            self.emitir(Instr.push(v))
        lRetorno = self.nuevaEtiqueta()
        self.emitir(Instr.push(lRetorno))
        self.emitir(Instr.jmp(nombre))
        self.emitir(Instr.label(lRetorno))
        t = None
        if devuelveValor:
            # siempre se desapila (aunque no se use) para mantener la pila balanceada
            t = self.nuevoTemp()
            self.emitir(Instr.pop(t))
        for v in reversed(guardar):
            self.emitir(Instr.pop(v))
        return t

    # ------------------------------------------------------------------
    #  Expresiones
    # ------------------------------------------------------------------

    def cola(self, primero, cola):
        """X : Y cola ;  cola : OP Y cola | ;   ->  t = izq OP der  (de izquierda a derecha)"""
        izq = self.visit(primero)
        while cola.getChildCount() > 0:
            op = cola.getChild(0).getText()
            self.pendientes.append(izq)
            der = self.visit(cola.getChild(1))
            self.pendientes.pop()
            t = self.nuevoTemp()
            self.emitir(Instr.asig(t, izq, op, der))
            izq = t
            cola = cola.getChild(2)
        return izq

    def visitOpal(self, ctx):
        return self.visit(ctx.oplor())

    def visitOplor(self, ctx):
        return self.cola(ctx.opland(), ctx.lor())

    def visitOpland(self, ctx):
        return self.cola(ctx.igualdad(), ctx.land())

    def visitIgualdad(self, ctx):
        return self.cola(ctx.comparacion(), ctx.ig())

    def visitComparacion(self, ctx):
        return self.cola(ctx.expresion(), ctx.comp())

    def visitExpresion(self, ctx):
        return self.cola(ctx.term(), ctx.e())

    def visitTerm(self, ctx):
        return self.cola(ctx.factor(), ctx.t())

    def visitFactor(self, ctx: compiladorParser.FactorContext):
        if ctx.NUMERO() is not None or ctx.CHAR_LITERAL() is not None:
            return ctx.getText()
        if ctx.llamada() is not None:
            return self.visitLlamada(ctx.llamada())
        if ctx.ID() is not None:
            return self.resolver(ctx.ID().getText())
        if ctx.opal() is not None:
            return self.visit(ctx.opal())
        # unarios: ! factor  |  - factor
        operando = self.visit(ctx.factor())
        t = self.nuevoTemp()
        self.emitir(Instr.unario(t, "!" if ctx.NOT() is not None else "-", operando))
        return t
