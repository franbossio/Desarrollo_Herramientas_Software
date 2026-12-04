class Instr:
    """
    Una instruccion de codigo de tres direcciones.

    tipo        formato
    --------    --------------------------
    'asig'      dst = a            (copia)
                dst = a op b       (operacion binaria)
    'unario'    dst = op a         (- o !)
    'label'     label etiqueta
    'jmp'       jmp etiqueta       (etiqueta puede ser un temporal: retorno de funcion)
    'if'        if a jmp etiqueta
    'ifnot'     ifnot a jmp etiqueta
    'push'      push a
    'pop'       pop dst
    """

    def __init__(self, tipo, dst=None, a=None, op=None, b=None, etiqueta=None):
        self.tipo = tipo
        self.dst = dst
        self.a = a
        self.op = op
        self.b = b
        self.etiqueta = etiqueta

    # ---------- constructores comodos ----------
    @staticmethod
    def asig(dst, a, op=None, b=None):
        return Instr("asig", dst=dst, a=a, op=op, b=b)

    @staticmethod
    def unario(dst, op, a):
        return Instr("unario", dst=dst, op=op, a=a)

    @staticmethod
    def label(etiqueta):
        return Instr("label", etiqueta=etiqueta)

    @staticmethod
    def jmp(etiqueta):
        return Instr("jmp", etiqueta=etiqueta)

    @staticmethod
    def si(a, etiqueta):
        return Instr("if", a=a, etiqueta=etiqueta)

    @staticmethod
    def sino(a, etiqueta):
        return Instr("ifnot", a=a, etiqueta=etiqueta)

    @staticmethod
    def push(a):
        return Instr("push", a=a)

    @staticmethod
    def pop(dst):
        return Instr("pop", dst=dst)

    # ---------- consultas ----------
    def esCopia(self):
        return self.tipo == "asig" and self.op is None

    def usos(self):
        """Operandos que la instruccion lee."""
        if self.tipo == "asig":
            return [self.a] if self.op is None else [self.a, self.b]
        if self.tipo in ("unario", "if", "ifnot", "push"):
            return [self.a]
        if self.tipo == "jmp":
            return [self.etiqueta]       # 'jmp t0' lee el temporal t0
        return []

    def definicion(self):
        """Variable/temporal que la instruccion escribe (o None)."""
        if self.tipo in ("asig", "unario", "pop"):
            return self.dst
        return None

    def reemplazarUso(self, viejo, nuevo):
        if self.tipo in ("asig", "unario", "if", "ifnot", "push"):
            if self.a == viejo:
                self.a = nuevo
            if self.tipo == "asig" and self.b == viejo:
                self.b = nuevo

    def copia(self):
        return Instr(self.tipo, self.dst, self.a, self.op, self.b, self.etiqueta)

    def __str__(self):
        if self.tipo == "asig":
            if self.op is None:
                return f"    {self.dst} = {self.a}"
            return f"    {self.dst} = {self.a} {self.op} {self.b}"
        if self.tipo == "unario":
            return f"    {self.dst} = {self.op}{self.a}"
        if self.tipo == "label":
            return f"label {self.etiqueta}"
        if self.tipo == "jmp":
            return f"    jmp {self.etiqueta}"
        if self.tipo == "if":
            return f"    if {self.a} jmp {self.etiqueta}"
        if self.tipo == "ifnot":
            return f"    ifnot {self.a} jmp {self.etiqueta}"
        if self.tipo == "push":
            return f"    push {self.a}"
        if self.tipo == "pop":
            return f"    pop {self.dst}"
        return f"    ?{self.tipo}"

    __repr__ = __str__
