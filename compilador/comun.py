"""Definiciones compartidas por todas las fases del compilador."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

NOMBRE_APP = 'KING$ III COMPILER'      # el nombre que se ve en la ventana, la bienvenida y la consola

PALABRAS_RESERVADAS = ('int', 'void', 'char', 'if', 'else', 'while', 'for', 'return', 'break', 'continue')
TIPOS = ('int', 'void', 'char')

ERROR = 'error'
AVISO = 'aviso'


# ----------------------------------------------------------------------
#  Aritmética con la semántica de C
# ----------------------------------------------------------------------
def entero32(x: int) -> int:
    """Reduce x a un entero de 32 bits con signo (desbordamiento como en C)."""
    return (x + 2 ** 31) % 2 ** 32 - 2 ** 31


def a_char(x: int) -> int:
    """Convierte x a char: entero de 8 bits con signo."""
    return (x + 2 ** 7) % 2 ** 8 - 2 ** 7


def div_c(a: int, b: int) -> int:
    """División entera truncada hacia cero, como en C (la de Python redondea hacia -infinito)."""
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def mod_c(a: int, b: int) -> int:
    """Resto con el signo del dividendo, como en C."""
    return a - b * div_c(a, b)


# Operadores binarios aritméticos y relacionales. Los usan tanto el
# optimizador (plegado de constantes) como la máquina virtual, así que los
# dos calculan exactamente lo mismo.
OPERACIONES = {
    '+': lambda a, b: entero32(a + b),
    '-': lambda a, b: entero32(a - b),
    '*': lambda a, b: entero32(a * b),
    '/': lambda a, b: entero32(div_c(a, b)),
    '%': lambda a, b: entero32(mod_c(a, b)),
    '<': lambda a, b: int(a < b),
    '>': lambda a, b: int(a > b),
    '<=': lambda a, b: int(a <= b),
    '>=': lambda a, b: int(a >= b),
    '==': lambda a, b: int(a == b),
    '!=': lambda a, b: int(a != b),
}


# ----------------------------------------------------------------------
#  Tokens y diagnósticos
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class Token:
    tipo: str        # 'kw' | 'id' | 'num' | 'str' | 'op' | 'eof'
    valor: object
    linea: int
    columna: int
    longitud: int = 1


INICIO = Token('pos', '', 1, 1, 1)   # posición genérica para errores sin ubicación concreta


@dataclass(frozen=True)
class Diagnostico:
    fase: str
    severidad: str   # ERROR | AVISO
    linea: int
    columna: int
    longitud: int
    mensaje: str

    @property
    def es_error(self) -> bool:
        return self.severidad == ERROR


class Diagnosticos:
    """Acumula los errores y avisos que reportan todas las fases."""

    def __init__(self):
        self.lista: List[Diagnostico] = []

    def _agregar(self, fase: str, severidad: str, pos: Token, mensaje: str) -> None:
        self.lista.append(Diagnostico(fase, severidad, pos.linea, pos.columna, pos.longitud or 1, mensaje))

    def error(self, fase: str, pos: Token, mensaje: str) -> None:
        self._agregar(fase, ERROR, pos, mensaje)

    def aviso(self, fase: str, pos: Token, mensaje: str) -> None:
        self._agregar(fase, AVISO, pos, mensaje)

    @property
    def n_errores(self) -> int:
        return sum(1 for d in self.lista if d.es_error)

    @property
    def n_avisos(self) -> int:
        return len(self.lista) - self.n_errores

    @property
    def hay_errores(self) -> bool:
        return any(d.es_error for d in self.lista)


class LimiteError(Exception):
    """El programa excede un límite del formato de código máquina."""
