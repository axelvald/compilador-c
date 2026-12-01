"""Fase 3: análisis semántico.

- Resuelve cada nombre a su símbolo (ámbitos anidados) y da a cada variable
  un `uid` único en todo el programa (x, x.1, ...).
- Comprueba tipos, arreglos, número y clase de argumentos, formatos de
  printf/scanf, break/continue fuera de bucles y returns.
- Análisis de flujo de "asignación definitiva": avisa cuando una variable
  local se puede leer por algún camino en el que todavía no se le asignó valor.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from .arbol import (Asignacion, Binaria, Bloque, Cadena, Continuar, Declaracion, Direccion, Expresion, Funcion,
                    Indice, ListaInicial, Llamada, Mientras, Numero, Para, Posfijo, Programa, Retorno, Romper,
                    Secuencia, Sentencia, SentenciaExpr, Si, Simbolo, Unaria, Variable)
from .comun import INICIO, OPERACIONES, Diagnosticos, Token, a_char, entero32

FASE = 'semántico'
RX_FORMATO = re.compile(r'%[dc]')
MAX_TAMANO_ARREGLO = 0xFFFF          # el tamaño se codifica en 16 bits


@dataclass
class Firma:
    tipo: str
    params: Optional[List[Tuple[str, bool]]]   # (tipo, es_arreglo); None: argumentos variables


# Estado del análisis de flujo: el conjunto de variables locales que tienen
# valor seguro en este punto, o None si este punto es inalcanzable (después
# de un return, break, continue o un bucle infinito): ahí no se avisa nada.
Asignadas = Optional[Set[Simbolo]]


def _unir(a: Asignadas, b: Asignadas) -> Asignadas:
    """Confluencia de dos caminos: solo es seguro lo que es seguro en ambos."""
    if a is None:
        return b
    if b is None:
        return a
    return a & b


def _siempre_verdadera(cond: Optional[Expresion]) -> bool:
    return cond is None or (isinstance(cond, Numero) and cond.valor != 0)


def evaluar_constante(e: Optional[Expresion]) -> Optional[int]:
    """Valor de una expresión formada solo por constantes (2 * 3 + 1), o None."""
    if isinstance(e, Numero):
        return e.valor
    if isinstance(e, Unaria):
        v = evaluar_constante(e.operando)
        if v is None:
            return None
        return entero32(-v) if e.op == '-' else int(not v)
    if isinstance(e, Binaria):
        a, b = evaluar_constante(e.izq), evaluar_constante(e.der)
        if a is None or b is None:
            return None
        if e.op == '&&':
            return int(bool(a) and bool(b))
        if e.op == '||':
            return int(bool(a) or bool(b))
        if e.op in ('/', '%') and b == 0:
            return None
        return OPERACIONES[e.op](a, b)
    return None


class AnalizadorSemantico:
    def __init__(self, diag: Diagnosticos):
        self.diag = diag
        self.funciones: Dict[str, Firma] = {'printf': Firma('int', None), 'scanf': Firma('int', None)}
        self.globales: Dict[str, Simbolo] = {}
        self.ambitos: List[Dict[str, Simbolo]] = [self.globales]
        self.uids_globales: Set[str] = set()
        self.uids = self.uids_globales
        self.funcion_actual: Optional[Funcion] = None
        self.asignadas: Asignadas = set()
        self.bucles: List[List[Asignadas]] = []   # por cada bucle abierto: estados en cada break
        self.tabla: List[tuple] = []             # filas de la tabla de símbolos

    def error(self, pos: Token, mensaje: str) -> None:
        self.diag.error(FASE, pos, mensaje)

    def aviso(self, pos: Token, mensaje: str) -> None:
        self.diag.aviso(FASE, pos, mensaje)

    # ------------------------------------------------------------ programa
    def analizar(self, programa: Programa) -> List[tuple]:
        # 1ª pasada: firmas de funciones y variables globales (permite llamar
        # a una función definida más abajo)
        for d in programa:
            if isinstance(d, Funcion):
                if d.nombre in self.funciones:
                    self.error(d.pos, f"función '{d.nombre}' ya definida")
                elif d.nombre in self.globales:
                    self.error(d.pos, f"'{d.nombre}' ya está declarado como variable global")
                else:
                    self.funciones[d.nombre] = Firma(d.tipo, [(p.tipo, p.es_arreglo) for p in d.params])
            else:
                self.global_(d)
        # 2ª pasada: cuerpos de las funciones
        for d in programa:
            if isinstance(d, Funcion):
                self.funcion(d)
        if 'main' not in self.funciones:
            self.error(INICIO, "no se encontró la función 'main'")
        return self.tabla

    def global_(self, d: Declaracion) -> None:
        if d.nombre in self.funciones:
            self.error(d.pos, f"'{d.nombre}' ya está declarado como función")
        if d.es_arreglo:
            self.declarar_arreglo(d, 'global')
            return
        valor = 0
        if isinstance(d.inicial, ListaInicial):
            self.error(d.inicial.pos, 'solo los arreglos se inicializan con { ... }')
        elif d.inicial:
            valor = evaluar_constante(d.inicial)
            if valor is None:
                self.error(d.inicial.pos, 'el inicializador global debe ser una constante')
                valor = 0
        sim = self.declarar(d, 'global')
        sim.valor_inicial = a_char(valor) if d.tipo == 'char' else entero32(valor)

    def funcion(self, f: Funcion) -> None:
        self.funcion_actual = f
        self.uids = set(self.uids_globales)
        self.ambitos = [self.globales, {}]   # parámetros y cuerpo comparten ámbito
        self.asignadas = set()
        self.bucles = []
        for p in f.params:
            self.declarar(p, 'param', arreglo=p.es_arreglo)
        for s in f.cuerpo.sentencias:
            self.sentencia(s)
        if f.tipo != 'void' and self.asignadas is not None:   # el final es alcanzable
            self.aviso(f.pos, f"la función '{f.nombre}' puede terminar sin devolver un valor")

    # ------------------------------------------------------------- símbolos
    def declarar(self, decl, clase: str, arreglo: bool = False, tamano: Optional[int] = None) -> Simbolo:
        """Declara una variable, arreglo o parámetro en el ámbito actual."""
        ambito = self.ambitos[-1]
        if decl.tipo == 'void':
            self.error(decl.pos, f"'{decl.nombre}' no puede ser de tipo void")
        if decl.nombre in ambito:
            self.error(decl.pos, f"redeclaración de '{decl.nombre}' en el mismo ámbito")
        uid, k = decl.nombre, 0
        while uid in self.uids:
            k += 1
            uid = f'{decl.nombre}.{k}'
        self.uids.add(uid)
        sim = Simbolo(decl.nombre, uid, clase, decl.tipo, arreglo=arreglo, tamano=tamano)
        ambito[decl.nombre] = sim
        decl.simbolo = sim
        donde = 'global' if clase == 'global' else self.funcion_actual.nombre
        tipo = f"{decl.tipo}[{tamano if tamano is not None else ''}]" if arreglo else decl.tipo
        self.tabla.append((donde, decl.nombre, tipo, clase, decl.pos.linea))
        return sim

    def declarar_arreglo(self, d: Declaracion, clase: str) -> Simbolo:
        tamano = None
        if d.tamano is not None:
            tamano = evaluar_constante(d.tamano)
            if tamano is None or tamano <= 0:
                self.error(d.tamano.pos, f"el tamaño del arreglo '{d.nombre}' debe ser una constante positiva")
                tamano = 1
            elif tamano > MAX_TAMANO_ARREGLO:
                self.error(d.tamano.pos, f"el arreglo '{d.nombre}' es demasiado grande (máximo {MAX_TAMANO_ARREGLO})")
                tamano = 1
        elementos: List[int] = []
        if d.inicial is not None and not isinstance(d.inicial, ListaInicial):
            self.error(d.inicial.pos, f"el arreglo '{d.nombre}' se inicializa con una lista {{ ... }}")
        elif d.inicial is not None:
            valores = d.inicial.elementos
            if tamano is None:
                tamano = len(valores) or None
            elif len(valores) > tamano:
                self.error(d.inicial.pos, f"demasiados valores para '{d.nombre}': {len(valores)} (tamaño {tamano})")
            for v in valores:
                if clase == 'global':
                    c = evaluar_constante(v)
                    if c is None:
                        self.error(v.pos, 'el inicializador global debe ser una constante')
                        c = 0
                    elementos.append(a_char(c) if d.tipo == 'char' else entero32(c))
                else:
                    self.valor(v)
        if tamano is None:
            self.error(d.pos, f"falta el tamaño del arreglo '{d.nombre}'")
            tamano = 1
        sim = self.declarar(d, clase, arreglo=True, tamano=tamano)
        sim.elementos = elementos
        return sim

    def buscar(self, nombre: str) -> Optional[Simbolo]:
        for ambito in reversed(self.ambitos):
            if nombre in ambito:
                return ambito[nombre]
        return None

    def resolver(self, var: Variable) -> Optional[Simbolo]:
        sim = self.buscar(var.nombre)
        if not sim:
            self.error(var.pos, f"variable '{var.nombre}' no declarada")
        var.simbolo = sim
        return sim

    # ------------------------------------------------------ análisis de flujo
    def leer(self, sim: Simbolo, pos: Token) -> None:
        if (sim.clase == 'local' and not sim.arreglo and self.asignadas is not None
                and sim not in self.asignadas):
            self.aviso(pos, f"'{sim.nombre}' se usa sin haberse inicializado")
            self.asignadas.add(sim)       # un solo aviso por variable en cada camino

    def escribir(self, sim: Simbolo) -> None:
        if self.asignadas is not None:
            self.asignadas.add(sim)

    def copia(self) -> Asignadas:
        return None if self.asignadas is None else set(self.asignadas)

    # ---------------------------------------------------------- expresiones
    def valor(self, e: Expresion) -> str:
        """Analiza una expresión cuyo valor se va a usar (no puede ser void)."""
        tipo = self.expresion(e)
        if tipo == 'void':
            self.error(e.pos, 'no se puede usar un valor void en una expresión')
        return tipo

    def expresion(self, e: Expresion) -> str:
        if isinstance(e, Numero):
            return 'int'
        if isinstance(e, Cadena):
            self.error(e.pos, 'las cadenas solo pueden usarse como primer argumento de printf o scanf')
            return 'int'
        if isinstance(e, Variable):
            sim = self.resolver(e)
            if not sim:
                return 'int'
            if sim.arreglo:
                self.error(e.pos, f"el arreglo '{e.nombre}' debe usarse con un índice, como {e.nombre}[i]")
            self.leer(sim, e.pos)
            return sim.tipo
        if isinstance(e, Indice):
            return self.indice(e)
        if isinstance(e, Direccion):
            self.error(e.pos, 'el operador & solo puede usarse en los argumentos de scanf')
            if isinstance(e.destino, (Variable, Indice)):
                self.destino(e.destino, lee=False)     # tomar la dirección no lee la variable
            else:
                self.expresion(e.destino)
            return 'int'
        if isinstance(e, Unaria):
            self.valor(e.operando)
            return 'int'
        if isinstance(e, Binaria):
            self.valor(e.izq)
            if e.op in ('&&', '||'):
                # el lado derecho puede no evaluarse: lo que asigne no es seguro
                antes = self.copia()
                self.valor(e.der)
                self.asignadas = antes
            else:
                self.valor(e.der)
            if e.op in ('/', '%') and isinstance(e.der, Numero) and e.der.valor == 0:
                self.error(e.der.pos, 'división entre cero')
            return 'int'
        if isinstance(e, (Asignacion, Posfijo)):
            if isinstance(e, Asignacion):
                self.valor(e.valor)
            lee = not (isinstance(e, Asignacion) and e.op == '=')    # x += 1 y x++ leen x
            self.destino(e.destino, lee)
            return 'int'
        return self.llamada(e)

    def indice(self, e: Indice) -> str:
        sim = self.resolver(e.arreglo)
        self.valor(e.indice)
        if not sim:
            return 'int'
        if not sim.arreglo:
            self.error(e.pos, f"'{sim.nombre}' no es un arreglo")
            return sim.tipo
        i = evaluar_constante(e.indice)
        if i is not None and sim.tamano is not None and not 0 <= i < sim.tamano:
            self.aviso(e.indice.pos, f"el índice {i} está fuera del arreglo '{sim.nombre}' (tamaño {sim.tamano})")
        return sim.tipo

    def destino(self, d, lee: bool) -> None:
        """Lado izquierdo de una asignación: una variable o un elemento de arreglo."""
        if isinstance(d, Indice):
            self.indice(d)
            return
        sim = self.resolver(d)
        if not sim:
            return
        if sim.arreglo:
            self.error(d.pos, f"no se puede asignar al arreglo '{d.nombre}' completo; asigna sus elementos")
            return
        if lee:
            self.leer(sim, d.pos)
        self.escribir(sim)

    def llamada(self, e: Llamada) -> str:
        firma = self.funciones.get(e.nombre)
        if not firma:
            self.error(e.pos, f"función '{e.nombre}' no declarada")
            for a in e.args:
                if not isinstance(a, Cadena):
                    self.expresion(a)
            return 'int'
        if firma.params is None:
            self.con_formato(e)
            return firma.tipo
        if len(e.args) != len(firma.params):
            self.error(e.pos, f"'{e.nombre}' espera {len(firma.params)} argumento(s) y recibió {len(e.args)}")
        for i, a in enumerate(e.args):
            if i < len(firma.params) and firma.params[i][1]:
                self.argumento_arreglo(a, firma.params[i][0], i + 1, e.nombre)
            else:
                self.valor(a)
        return firma.tipo

    def argumento_arreglo(self, a: Expresion, tipo: str, n: int, funcion: str) -> None:
        if isinstance(a, Variable):
            sim = self.resolver(a)
            if sim and sim.arreglo:
                if sim.tipo != tipo:
                    self.error(a.pos, f"el argumento {n} de '{funcion}' debe ser un arreglo de {tipo}, "
                                      f"no de {sim.tipo}")
                return
            if not sim:
                return
        else:
            self.expresion(a)
        self.error(a.pos, f"el argumento {n} de '{funcion}' debe ser un arreglo de {tipo}")

    def con_formato(self, e: Llamada) -> None:
        """printf y scanf: cadena de formato + tantos valores como pida."""
        if not e.args or not isinstance(e.args[0], Cadena):
            self.error(e.pos, f'{e.nombre} requiere una cadena de formato como primer argumento')
        else:
            pedidos = len(RX_FORMATO.findall(e.args[0].valor.replace('%%', '')))
            pasados = len(e.args) - 1
            if pedidos != pasados:
                self.error(e.args[0].pos, f'el formato pide {pedidos} valor(es) y se pasaron {pasados}')
        for a in e.args[1:]:
            if e.nombre == 'printf':
                self.valor(a)
            else:
                self.destino_scanf(a)

    def destino_scanf(self, a: Expresion) -> None:
        if not isinstance(a, Direccion):
            self.error(a.pos, 'los argumentos de scanf deben ser direcciones, como &x o &a[i]')
            self.expresion(a)
            return
        d = a.destino
        if isinstance(d, Variable):
            sim = self.buscar(d.nombre)
            if sim and sim.arreglo:
                self.error(d.pos, f"para leer en el arreglo '{d.nombre}' indica el elemento: &{d.nombre}[i]")
                d.simbolo = sim
                return
            self.destino(d, lee=False)
        elif isinstance(d, Indice):
            self.indice(d)
        else:
            self.error(a.pos, 'el operador & necesita una variable o un elemento de arreglo')
            self.expresion(d)

    # ----------------------------------------------------------- sentencias
    def bucle(self, cuerpo: Sentencia, antes: Asignadas, infinito: bool, paso: Optional[Expresion] = None) -> None:
        """Analiza el cuerpo de un bucle y calcula el estado de flujo a la salida."""
        self.bucles.append([])
        self.sentencia(cuerpo)
        if paso is not None:
            if self.asignadas is None and antes is not None:
                self.asignadas = set(antes)      # un continue también llega al paso del for
            self.expresion(paso)
        rupturas = self.bucles.pop()
        estado = None if infinito else antes       # el cuerpo puede ejecutarse 0 veces
        for r in rupturas:
            estado = _unir(estado, r)
        self.asignadas = estado

    def sentencia(self, s: Sentencia) -> None:
        if isinstance(s, Bloque):
            self.ambitos.append({})
            for x in s.sentencias:
                self.sentencia(x)
            self.ambitos.pop()
        elif isinstance(s, Secuencia):
            for x in s.sentencias:
                self.sentencia(x)
        elif isinstance(s, Declaracion):
            if s.es_arreglo:
                self.escribir(self.declarar_arreglo(s, 'local'))
                return
            if isinstance(s.inicial, ListaInicial):
                self.error(s.inicial.pos, 'solo los arreglos se inicializan con { ... }')
            elif s.inicial:
                self.valor(s.inicial)
            sim = self.declarar(s, 'local')
            if s.inicial:
                self.escribir(sim)
        elif isinstance(s, SentenciaExpr):
            self.expresion(s.expr)
        elif isinstance(s, Si):
            self.valor(s.cond)
            antes = self.copia()
            self.sentencia(s.entonces)
            tras_entonces = self.asignadas
            self.asignadas = antes
            if s.sino:
                self.sentencia(s.sino)
            self.asignadas = _unir(tras_entonces, self.asignadas)
        elif isinstance(s, Mientras):
            self.valor(s.cond)
            self.bucle(s.cuerpo, self.copia(), _siempre_verdadera(s.cond))
        elif isinstance(s, Para):
            self.ambitos.append({})
            if isinstance(s.inicio, Secuencia):
                self.sentencia(s.inicio)
            elif s.inicio:
                self.expresion(s.inicio)
            if s.cond:
                self.valor(s.cond)
            self.bucle(s.cuerpo, self.copia(), _siempre_verdadera(s.cond), s.paso)
            self.ambitos.pop()
        elif isinstance(s, (Romper, Continuar)):
            nombre = 'break' if isinstance(s, Romper) else 'continue'
            if not self.bucles:
                self.error(s.pos, f'{nombre} solo puede usarse dentro de un bucle')
            elif isinstance(s, Romper):
                self.bucles[-1].append(self.copia())
            self.asignadas = None            # lo que sigue es inalcanzable
        elif isinstance(s, Retorno):
            if self.funcion_actual.tipo == 'void':
                if s.valor:
                    self.error(s.pos, 'una función void no puede devolver un valor')
            elif not s.valor:
                self.error(s.pos, 'se esperaba un valor en return')
            if s.valor:
                self.valor(s.valor)
            self.asignadas = None            # lo que sigue es inalcanzable


def analizar(programa: Programa, diag: Diagnosticos) -> List[tuple]:
    """Analiza el programa (anotando los símbolos en el AST) y devuelve la tabla de símbolos."""
    return AnalizadorSemantico(diag).analizar(programa)
