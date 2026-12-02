"""Árbol de sintaxis abstracta (AST) y símbolos.

Cada clase es un tipo de nodo. `pos` es el token donde empieza el nodo (para
ubicar los diagnósticos) y `simbolo` lo rellena el análisis semántico.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from typing import List, Optional, Union

from .comun import Token


@dataclass(eq=False)
class Simbolo:
    nombre: str
    uid: str                 # nombre único en todo el programa: x, x.1, x.2...
    clase: str               # 'global' | 'local' | 'param'
    tipo: str                # 'int' | 'char' (en un arreglo, el tipo de sus elementos)
    valor_inicial: int = 0   # solo para variables globales
    arreglo: bool = False
    tamano: Optional[int] = None                          # None: parámetro arreglo (int v[])
    elementos: List[int] = field(default_factory=list)    # valores iniciales de un arreglo global


# ----------------------------------------------------------------- expresiones
@dataclass(eq=False)
class Numero:
    valor: int
    pos: Token


@dataclass(eq=False)
class Cadena:
    valor: str
    pos: Token


@dataclass(eq=False)
class Variable:
    nombre: str
    pos: Token
    simbolo: Optional[Simbolo] = None


@dataclass(eq=False)
class Indice:
    """Acceso a un elemento de un arreglo: a[i]."""
    arreglo: Variable
    indice: 'Expresion'
    pos: Token


@dataclass(eq=False)
class Direccion:
    """&x o &a[i]; solo se admite como argumento de scanf."""
    destino: 'Expresion'
    pos: Token


@dataclass(eq=False)
class ListaInicial:
    """{1, 2, 3}: inicializador de un arreglo."""
    elementos: List['Expresion']
    pos: Token


@dataclass(eq=False)
class Unaria:
    op: str                  # '-' | '!'
    operando: 'Expresion'
    pos: Token


@dataclass(eq=False)
class Binaria:
    op: str
    izq: 'Expresion'
    der: 'Expresion'
    pos: Token


@dataclass(eq=False)
class Asignacion:
    op: str                  # '=' | '+=' | '-=' | '*=' | '/='
    destino: Union[Variable, Indice]
    valor: 'Expresion'
    pos: Token


@dataclass(eq=False)
class Posfijo:
    """x++ o x--: su valor es el de x ANTES de modificarla."""
    op: str                  # '++' | '--'
    destino: Union[Variable, Indice]
    pos: Token


@dataclass(eq=False)
class Llamada:
    nombre: str
    args: List['Expresion']
    pos: Token


Expresion = Union[Numero, Cadena, Variable, Indice, Direccion, Unaria, Binaria, Asignacion, Posfijo, Llamada]


# ------------------------------------------------------------------ sentencias
@dataclass(eq=False)
class Declaracion:
    tipo: str
    nombre: str
    inicial: Union[Expresion, ListaInicial, None]
    pos: Token
    es_global: bool = False
    simbolo: Optional[Simbolo] = None
    es_arreglo: bool = False
    tamano: Optional[Expresion] = None       # int a[tamano]; None en int a[] = {...}


@dataclass(eq=False)
class Secuencia:
    """Varias declaraciones en una sola línea: int a, b = 2;"""
    sentencias: List[Declaracion]


@dataclass(eq=False)
class Bloque:
    sentencias: List['Sentencia']
    pos: Token


@dataclass(eq=False)
class SentenciaExpr:
    expr: Expresion
    pos: Token


@dataclass(eq=False)
class Si:
    cond: Expresion
    entonces: 'Sentencia'
    sino: Optional['Sentencia']
    pos: Token


@dataclass(eq=False)
class Mientras:
    cond: Expresion
    cuerpo: 'Sentencia'
    pos: Token


@dataclass(eq=False)
class Para:
    inicio: Union[Secuencia, Expresion, None]
    cond: Optional[Expresion]
    paso: Optional[Expresion]
    cuerpo: 'Sentencia'
    pos: Token


@dataclass(eq=False)
class Retorno:
    valor: Optional[Expresion]
    pos: Token


@dataclass(eq=False)
class Romper:
    """break"""
    pos: Token


@dataclass(eq=False)
class Continuar:
    """continue"""
    pos: Token


Sentencia = Union[Declaracion, Secuencia, Bloque, SentenciaExpr, Si, Mientras, Para, Retorno, Romper, Continuar]


# ------------------------------------------------------------------ programa
@dataclass(eq=False)
class Parametro:
    tipo: str
    nombre: str
    pos: Token
    simbolo: Optional[Simbolo] = None
    es_arreglo: bool = False                 # int v[]


@dataclass(eq=False)
class Funcion:
    tipo: str
    nombre: str
    params: List[Parametro]
    cuerpo: Bloque
    pos: Token


Programa = List[Union[Funcion, Declaracion]]


# ----------------------------------------------------------------- utilidades
_OCULTOS = ('pos', 'simbolo')


def a_dict(nodo):
    """Convierte el AST en diccionarios y listas (para exportarlo como JSON)."""
    if isinstance(nodo, list):
        return [a_dict(x) for x in nodo]
    if is_dataclass(nodo):
        d = {'nodo': type(nodo).__name__}
        for f in fields(nodo):
            if f.name not in _OCULTOS:
                d[f.name] = a_dict(getattr(nodo, f.name))
        return d
    return nodo
