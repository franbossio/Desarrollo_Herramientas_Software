grammar compilador;

// ============================================================
//                     REGLAS LEXICAS
// ============================================================

fragment LETRA : [A-Za-z] ;
fragment DIGITO : [0-9] ;

PA : '(' ;
PC : ')' ;
LLA : '{' ;
LLC : '}' ;
PYC : ';' ;
COMA : ',' ;

// Los operadores de dos caracteres van antes que los de uno
// (ANTLR elige el match mas largo, pero asi queda mas claro)
IGUAL : '==' ;
DISTINTO : '!=' ;
MENORIGUAL : '<=' ;
MAYORIGUAL : '>=' ;
AND : '&&' ;
OR : '||' ;
CONTADOR : '++' ;
DESCONTAR : '--' ;

ASIG : '=' ;
SUMA : '+' ;
RESTA : '-' ;
MULT : '*' ;
DIV : '/' ;
MOD : '%' ;
MENOR : '<' ;
MAYOR : '>' ;
NOT : '!' ;

// Los numeros negativos se reconocen en el parser con el menos
// unario (factor : RESTA factor), asi "x-5" no se tokeniza como "x" "-5"
NUMERO : DIGITO+ ('.' DIGITO+)? ;
CHAR_LITERAL : '\'' ~['\\\r\n] '\'' ;

// Palabras reservadas (antes que ID)
INT : 'int' ;
DOUBLE : 'double' ;
FLOAT : 'float' ;
CHAR : 'char' ;
VOID : 'void' ;
IF : 'if' ;
ELSE : 'else' ;
FOR : 'for' ;
WHILE : 'while' ;
RETURN : 'return' ;

ID : (LETRA | '_') (LETRA | DIGITO | '_')* ;

COMENTARIO_LINEA : '//' ~[\r\n]* -> skip ;
COMENTARIO_BLOQUE : '/*' .*? '*/' -> skip ;
WS : [ \n\r\t]+ -> skip ;

// Cualquier otro caracter: se informa como error lexico
OTRO : . ;


// ============================================================
//                   REGLAS SINTACTICAS
// ============================================================

programa : instrucciones EOF ;

instrucciones : instruccion instrucciones
              |
              ;

instruccion : declaracion
            | asignacion PYC
            | llamada PYC
            | contador PYC
            | iif
            | iwhile
            | ifor
            | bloque
            | prototipo
            | funcion
            | retorno
            | PYC                       // instruccion vacia
            ;

bloque : LLA instrucciones LLC ;

// ------------------- Declaraciones --------------------------
// int x;   int x = 0;   int x, y, z;   int x = 0, y, z = x;

declaracion : tipo ID inic listavar PYC ;

listavar : COMA ID inic listavar
         |
         ;

inic : ASIG opal
     |
     ;

tipo : INT
     | DOUBLE
     | FLOAT
     | CHAR
     ;

asignacion : ID ASIG opal ;

// ------------------- Estructuras de control -----------------

iif : IF PA opal PC instruccion ielse ;

ielse : ELSE instruccion
      |
      ;

iwhile : WHILE PA opal PC instruccion ;

// for (inicializacion ; condicion ; incremento) instruccion
ifor : FOR PA forInic PYC forCond PYC contador PC instruccion ;

forInic : asignacion
        |
        ;

forCond : opal
        |
        ;

contador : CONTADOR ID
         | DESCONTAR ID
         | ID CONTADOR
         | ID DESCONTAR
         | asignacion
         |
         ;

// ------------------- Funciones ------------------------------
// Prototipo:   int f(int a, double b);
// Definicion:  int f(int a, double b) { ... return a; }

prototipo : tipoFuncion ID PA parametros PC PYC ;

funcion : tipoFuncion ID PA parametros PC bloque ;

tipoFuncion : tipo
            | VOID
            ;

parametros : parametro listaParametros
           |
           ;

listaParametros : COMA parametro listaParametros
                |
                ;

parametro : tipo ID ;

retorno : RETURN opal PYC
        | RETURN PYC
        ;

// f(a, b + 1)  -- puede ser instruccion o parte de una expresion
llamada : ID PA argumentos PC ;

argumentos : opal listaArgumentos
           |
           ;

listaArgumentos : COMA opal listaArgumentos
                |
                ;

// ------------------- Expresiones ----------------------------
// Precedencia (de menor a mayor):
//   ||   &&   == !=   < > <= >=   + -   * / %   unarios (! -)

opal : oplor ;

oplor : opland lor ;
lor : OR opland lor
    |
    ;

opland : igualdad land ;
land : AND igualdad land
     |
     ;

igualdad : comparacion ig ;
ig : IGUAL comparacion ig
   | DISTINTO comparacion ig
   |
   ;

comparacion : expresion comp ;
comp : MENOR expresion comp
     | MAYOR expresion comp
     | MENORIGUAL expresion comp
     | MAYORIGUAL expresion comp
     |
     ;

expresion : term e ;
e : SUMA term e
  | RESTA term e
  |
  ;

term : factor t ;
t : MULT factor t
  | DIV factor t
  | MOD factor t
  |
  ;

factor : NUMERO
       | CHAR_LITERAL
       | llamada
       | ID
       | PA opal PC
       | NOT factor
       | RESTA factor
       ;
