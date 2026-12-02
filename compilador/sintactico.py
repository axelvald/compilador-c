"""Fase 2: análisis sintáctico por descenso recursivo. Produce el AST.

Gramática (simplificada):
    programa    → (funcion | declaracion)*
    funcion     → tipo ID '(' parametros ')' bloque
    declaracion → tipo ID ['[' [expresion] ']'] ['=' (expresion | '{' expresiones '}')] ';'
    sentencia   → bloque | declaracion | if | while | for | return | break ';' | continue ';'
                | expresion ';'
    expresion   → binaria [op_asignacion expresion]
    binaria     → niveles de precedencia ||, &&, ==, <, +, *  → unaria
    unaria      → ('-' | '!' | '+') unaria | '&' primaria | primaria
    primaria    → NUM | CADENA | ID '(' args ')' | lvalor ['++' | '--'] | '(' expresion ')'
    lvalor      → ID | ID '[' expresion ']'

Ante un error se usa recuperación en modo pánico: se descarta hasta el
siguiente ';' o '}' y se sigue analizando, para reportar varios errores.
"""
from __future__ import annotations

from typing import List, Optional

from .arbol import (Asignacion, Binaria, Bloque, Cadena, Continuar, Declaracion, Direccion, Expresion, Funcion,
                    Indice, ListaInicial, Llamada, Mientras, Numero, Para, Parametro, Posfijo, Programa, Retorno,
                    Romper, Secuencia, Sentencia, SentenciaExpr, Si, Unaria, Variable)
from .comun import TIPOS, Diagnosticos, Token

FASE = 'sintáctico'

# de menor a mayor precedencia
NIVELES = (('||',), ('&&',), ('==', '!='), ('<', '>', '<=', '>='), ('+', '-'), ('*', '/', '%'))
OPS_ASIGNACION = ('=', '+=', '-=', '*=', '/=')
INICIO_SENTENCIA = TIPOS + ('if', 'while', 'for', 'return', 'break', 'continue')


class ErrorSintactico(Exception):
    """Interrumpe la regla actual; quien la captura resincroniza el parser."""


class Parser:
    def __init__(self, tokens: List[Token], diag: Diagnosticos):
        self.tokens = tokens
        self.p = 0
        self.diag = diag

    # ----------------------------------------------------------- utilidades
    def actual(self) -> Token:
        return self.tokens[self.p]

    def ver(self, k: int) -> Token:
        """Token k posiciones más adelante (sin pasar del fin de archivo)."""
        return self.tokens[min(self.p + k, len(self.tokens) - 1)]

    def avanzar(self) -> Token:
        t = self.actual()
        if t.tipo != 'eof':
            self.p += 1
        return t

    def es(self, valor: str) -> bool:
        t = self.actual()
        return t.valor == valor and t.tipo in ('op', 'kw')

    def es_alguno(self, valores) -> bool:
        return any(self.es(v) for v in valores)

    def es_tipo(self) -> bool:
        t = self.actual()
        return t.tipo == 'kw' and t.valor in TIPOS

    def error(self, mensaje: str, pos: Optional[Token] = None):
        self.diag.error(FASE, pos or self.actual(), mensaje)
        raise ErrorSintactico()

    def esperar(self, valor: str) -> Token:
        if self.es(valor):
            return self.avanzar()
        # un ';' faltante se señala al final de la línea anterior, no en el token siguiente
        pos = self.tokens[self.p - 1] if valor == ';' and self.p > 0 else self.actual()
        self.error(f"se esperaba '{valor}' pero se encontró '{self.actual().valor}'", pos)

    def identificador(self) -> Token:
        if self.actual().tipo == 'id':
            return self.avanzar()
        self.error(f"se esperaba un identificador pero se encontró '{self.actual().valor}'")

    def inicia_sentencia(self) -> bool:
        t = self.actual()
        return t.tipo == 'kw' and t.valor in INICIO_SENTENCIA

    def saltar_bloque(self) -> None:
        """Salta un bloque '{ ... }' completo, respetando los bloques anidados."""
        profundidad = 0
        while self.actual().tipo != 'eof':
            if self.es('{'):
                profundidad += 1
            elif self.es('}'):
                profundidad -= 1
                if profundidad == 0:
                    self.p += 1
                    return
            self.p += 1

    def sincronizar(self, inicio: int) -> None:
        """Recuperación en modo pánico tras un error en la sentencia que empezó en `inicio`.

        Descarta tokens hasta un punto seguro para seguir analizando:
          - después de un ';'
          - antes de una '}' (cierra el bloque que contiene la sentencia)
          - antes de una palabra que inicia otra sentencia (int, if, while...)
          - después de un bloque '{...}' completo: es el cuerpo de la
            sentencia con error (p. ej. `while (a < 10 { ... }`), y saltarlo
            entero evita confundir su '}' con el cierre del bloque exterior.
        """
        while self.actual().tipo != 'eof':
            if self.es(';'):
                self.p += 1
                break
            if self.es('}') or self.inicia_sentencia():
                break
            if self.es('{'):
                self.saltar_bloque()
                break
            self.p += 1
        if self.p == inicio and self.actual().tipo != 'eof':
            self.p += 1      # garantiza avanzar al menos un token

    # ---------------------------------------------------------- expresiones
    def primaria(self) -> Expresion:
        t = self.actual()
        if t.tipo == 'num':
            self.avanzar()
            return Numero(t.valor, t)
        if t.tipo == 'str':
            self.avanzar()
            return Cadena(t.valor, t)
        if t.tipo == 'id':
            self.avanzar()
            if self.es('('):
                self.avanzar()
                return Llamada(t.valor, self.argumentos(), t)
            destino = Variable(t.valor, t)
            if self.es('['):
                self.avanzar()
                indice = self.expresion()
                self.esperar(']')
                destino = Indice(destino, indice, t)
            if self.es_alguno(('++', '--')):
                return Posfijo(self.avanzar().valor, destino, t)
            return destino
        if self.es('('):
            self.avanzar()
            e = self.expresion()
            self.esperar(')')
            return e
        self.error(f"expresión inesperada '{t.valor}'")

    def argumentos(self) -> List[Expresion]:
        args = []
        if not self.es(')'):
            args.append(self.expresion())
            while self.es(','):
                self.avanzar()
                args.append(self.expresion())
        self.esperar(')')
        return args

    def unaria(self) -> Expresion:
        if self.es('&'):
            t = self.avanzar()
            return Direccion(self.primaria(), t)
        if self.es_alguno(('-', '!', '+')):
            t = self.avanzar()
            e = self.unaria()
            return e if t.valor == '+' else Unaria(t.valor, e, t)
        return self.primaria()

    def binaria(self, nivel: int = 0) -> Expresion:
        if nivel == len(NIVELES):
            return self.unaria()
        izq = self.binaria(nivel + 1)
        while self.es_alguno(NIVELES[nivel]):
            t = self.avanzar()
            izq = Binaria(t.valor, izq, self.binaria(nivel + 1), t)
        return izq

    def expresion(self) -> Expresion:
        izq = self.binaria()
        if self.es_alguno(OPS_ASIGNACION):
            t = self.avanzar()
            if not isinstance(izq, (Variable, Indice)):
                self.error('el lado izquierdo de la asignación debe ser una variable o un elemento de arreglo',
                           izq.pos)
            return Asignacion(t.valor, izq, self.expresion(), t)
        return izq

    # ----------------------------------------------------------- sentencias
    def declaracion(self, es_global: bool) -> List[Declaracion]:
        tipo = self.avanzar().valor
        decls = []
        while True:
            t = self.identificador()
            es_arreglo, tamano, inicial = False, None, None
            if self.es('['):
                self.avanzar()
                es_arreglo = True
                if not self.es(']'):
                    tamano = self.expresion()
                self.esperar(']')
            if self.es('='):
                self.avanzar()
                inicial = self.lista_inicial() if self.es('{') else self.expresion()
            decls.append(Declaracion(tipo, t.valor, inicial, t, es_global, es_arreglo=es_arreglo, tamano=tamano))
            if not self.es(','):
                break
            self.avanzar()
        self.esperar(';')
        return decls

    def lista_inicial(self) -> ListaInicial:
        t = self.esperar('{')
        elementos = []
        while not self.es('}'):
            elementos.append(self.expresion())
            if not self.es(','):
                break
            self.avanzar()            # se admite una coma final: {1, 2, 3,}
        self.esperar('}')
        return ListaInicial(elementos, t)

    def sentencia(self) -> Sentencia:
        t = self.actual()
        if self.es('{'):
            return self.bloque()
        if self.es_tipo():
            decls = self.declaracion(False)
            return decls[0] if len(decls) == 1 else Secuencia(decls)
        if self.es('if'):
            self.avanzar()
            self.esperar('(')
            cond = self.expresion()
            self.esperar(')')
            entonces = self.sentencia()
            sino = None
            if self.es('else'):
                self.avanzar()
                sino = self.sentencia()
            return Si(cond, entonces, sino, t)
        if self.es('while'):
            self.avanzar()
            self.esperar('(')
            cond = self.expresion()
            self.esperar(')')
            return Mientras(cond, self.sentencia(), t)
        if self.es('for'):
            return self.para()
        if self.es('return'):
            self.avanzar()
            valor = None if self.es(';') else self.expresion()
            self.esperar(';')
            return Retorno(valor, t)
        if self.es('break') or self.es('continue'):
            self.avanzar()
            self.esperar(';')
            return Romper(t) if t.valor == 'break' else Continuar(t)
        e = self.expresion()
        self.esperar(';')
        return SentenciaExpr(e, t)

    def para(self) -> Para:
        t = self.avanzar()
        self.esperar('(')
        inicio = cond = paso = None
        if self.es_tipo():
            inicio = Secuencia(self.declaracion(False))     # consume el ';'
        else:
            if not self.es(';'):
                inicio = self.expresion()
            self.esperar(';')
        if not self.es(';'):
            cond = self.expresion()
        self.esperar(';')
        if not self.es(')'):
            paso = self.expresion()
        self.esperar(')')
        return Para(inicio, cond, paso, self.sentencia(), t)

    def bloque(self) -> Bloque:
        t = self.esperar('{')
        sentencias = []
        while not self.es('}') and self.actual().tipo != 'eof':
            inicio = self.p
            try:
                sentencias.append(self.sentencia())
            except ErrorSintactico:
                self.sincronizar(inicio)
        if self.es('}'):
            self.avanzar()
        else:
            self.diag.error(FASE, self.tokens[self.p - 1], "falta '}' para cerrar el bloque")
        return Bloque(sentencias, t)

    # ------------------------------------------------------------- programa
    def es_inicio_de_funcion(self) -> bool:
        return self.ver(1).tipo == 'id' and self.ver(2).tipo == 'op' and self.ver(2).valor == '('

    def funcion(self) -> Funcion:
        tipo = self.avanzar().valor
        nombre = self.avanzar()
        self.esperar('(')
        params = []
        if self.es('void') and self.ver(1).valor == ')':
            self.avanzar()
        elif not self.es(')'):
            while True:
                if not self.es_tipo():
                    self.error('se esperaba el tipo del parámetro')
                ptipo = self.avanzar().valor
                pnombre = self.identificador()
                es_arreglo = self.es('[')
                if es_arreglo:            # int v[] o int v[10]: el tamaño se ignora, como en C
                    self.avanzar()
                    if not self.es(']'):
                        self.expresion()
                    self.esperar(']')
                params.append(Parametro(ptipo, pnombre.valor, pnombre, es_arreglo=es_arreglo))
                if not self.es(','):
                    break
                self.avanzar()
        self.esperar(')')
        return Funcion(tipo, nombre.valor, params, self.bloque(), nombre)

    def programa(self) -> Programa:
        resultado = []
        while self.actual().tipo != 'eof':
            inicio = self.p
            try:
                if not self.es_tipo():
                    self.error(f"se esperaba un tipo (int, void, char) pero se encontró '{self.actual().valor}'")
                if self.es_inicio_de_funcion():
                    resultado.append(self.funcion())
                else:
                    resultado.extend(self.declaracion(True))
            except ErrorSintactico:
                self.sincronizar(inicio)
        return resultado


def analizar(tokens: List[Token], diag: Diagnosticos) -> Programa:
    return Parser(tokens, diag).programa()
