from abc import ABC


class ID(ABC):
    def __init__(self, nombre, tipoDato, linea=0):
        self.nombre = nombre
        self.tipoDato = tipoDato
        self.linea = linea
        self.inicializado = False
        self.usado = False

    # Métodos getters
    def getNombre(self):
        return self.nombre

    def getTipoDato(self):
        return self.tipoDato

    def getLinea(self):
        return self.linea

    def getInicializado(self):
        return self.inicializado

    def getUsado(self):
        return self.usado

    # Métodos setters
    def setInicializado(self, valor=True):
        self.inicializado = valor

    def setUsado(self, valor=True):
        self.usado = valor


class Variable(ID):
    def __init__(self, nombre, tipoDato, linea=0):
        super().__init__(nombre, tipoDato, linea)

    def __str__(self):
        return (f"{'variable':<9} {self.nombre:<12} {self.tipoDato:<7} "
                f"inicializada={'si' if self.inicializado else 'no':<3} "
                f"usada={'si' if self.usado else 'no'}")


class Funcion(ID):
    def __init__(self, nombre, tipoDato, args=None, linea=0):
        super().__init__(nombre, tipoDato, linea)
        # Lista de tipos de los parametros, en orden. Ej: ['int', 'float']
        self.args = args if args else []
        # True cuando se encontro el cuerpo (no solo el prototipo)
        self.definida = False

    def getListaArgs(self):
        return self.args

    def getDefinida(self):
        return self.definida

    def setDefinida(self, valor=True):
        self.definida = valor

    def __str__(self):
        firma = f"{self.tipoDato} {self.nombre}({', '.join(self.args)})"
        return (f"{'funcion':<9} {firma:<20} "
                f"definida={'si' if self.definida else 'no':<3} "
                f"usada={'si' if self.usado else 'no'}")


class Contexto:
    def __init__(self, nombre="global"):
        self.nombre = nombre
        # Diccionario {nombre: ID}
        self.simbolos = {}#hacer que sea dic

    def addSimbolo(self, id_obj):
        self.simbolos[id_obj.getNombre()] = id_obj

    def buscarSimbolo(self, nombre):
        return self.simbolos.get(nombre, None)

    def __str__(self):
        lineas = [f"  Contexto '{self.nombre}':"]
        if not self.simbolos:
            lineas.append("    (vacio)")
        for simbolo in self.simbolos.values():
            lineas.append(f"    {simbolo}")
        return "\n".join(lineas)


class TS:
    _instance = None

    def __init__(self):
        self.contextos = [] #tiene que existir contexto global

    @staticmethod
    def getTablaSimbolo():
        if TS._instance is None:
            TS._instance = TS()
        return TS._instance

    @staticmethod
    def reset():
        """Descarta la tabla actual (util para compilar varios archivos)."""
        TS._instance = None

    def addContexto(self, nombre="global"):
        self.contextos.append(Contexto(nombre))

    def delContexto(self):
        """Saca el contexto actual y lo devuelve (para poder reportarlo)."""
        if self.contextos:
            return self.contextos.pop()
        return None

    def contextoActual(self):
        return self.contextos[-1] if self.contextos else None

    def addSimbolo(self, simbolo):#siempre hay un contexxto, no hace falta
        if self.contextos:
            self.contextos[-1].addSimbolo(simbolo)

    def buscarSimbolo(self, nombre):
        # Busca desde el contexto más interno al más externo
        for contexto in reversed(self.contextos):
            s = contexto.buscarSimbolo(nombre)
            if s:
                return s
        return None

    def buscarSimboloContexto(self, nombre):
        # Busca solo en el contexto actual
        if self.contextos:
            return self.contextos[-1].buscarSimbolo(nombre)
        return None
