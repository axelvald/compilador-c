"""Fase 8: máquina virtual de pila que ejecuta el código máquina.

Estado de la máquina:
  pila      operandos de los cálculos
  locales   variables de la función en curso (una ranura por variable)
  globales  variables globales
  memoria   arreglos. Cada arreglo ocupa n+1 celdas: su tamaño y luego sus
            elementos; su "dirección" es la celda del primer elemento. Así
            cada acceso puede comprobar que el índice esté dentro del arreglo.
  marcos    por cada llamada en curso: a dónde volver, las variables locales
            de quien llamó y hasta dónde llegaba la memoria (lo que la
            función reserve se libera al volver)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .comun import OPERACIONES, a_char, entero32
from .ensamblador import OP_BINARIO, OPCODES, Ensamblado

LIMITE_PASOS = 10_000_000
LIMITE_MEMORIA = 1_000_000          # celdas para arreglos
SIMBOLO_BINARIO = {op: simbolo for simbolo, op in OP_BINARIO.items()}   # 'ADD' -> '+'
RX_PRINTF = re.compile(r'%([dc%])')
RX_ENTERO = re.compile(r'[+-]?\d+')


class ErrorEjecucion(Exception):
    """Error del programa del usuario (no del compilador)."""


@dataclass
class Ejecucion:
    salida: str
    codigo_salida: Optional[int] = None
    error: Optional[str] = None
    error_interno: bool = False       # fallo de la propia máquina virtual

    @property
    def fallo(self) -> bool:
        return self.error is not None

    @property
    def texto(self) -> str:
        if self.error is None:
            return f'{self.salida}\n[proceso terminado con código {self.codigo_salida}]'
        tipo = 'error interno de la máquina virtual' if self.error_interno else 'error en ejecución'
        return f'{self.salida}\n[{tipo}: {self.error}]'


def formatear_printf(formato: str, args: List[int]) -> str:
    valores = iter(args)

    def sustituir(m):
        if m.group(1) == '%':
            return '%'
        v = next(valores)
        return str(v) if m.group(1) == 'd' else chr(v & 0xFF)

    return RX_PRINTF.sub(sustituir, formato)


class Entrada:
    """La entrada estándar del programa (lo que leerá scanf)."""

    def __init__(self, texto: str):
        self.texto = texto
        self.pos = 0

    def saltar_espacios(self) -> None:
        while self.pos < len(self.texto) and self.texto[self.pos].isspace():
            self.pos += 1

    def agotada(self) -> bool:
        return self.pos >= len(self.texto)

    def scanf(self, formato: str, actuales: List[int]) -> Tuple[List[int], int]:
        """Lee según `formato`. Devuelve los valores (los que no se pudieron leer
        conservan su valor actual) y cuántos se leyeron: -1 (EOF) si la entrada
        se acabó antes de leer el primero, como en C."""
        valores, leidos, sin_entrada = list(actuales), 0, False
        i = 0
        while i < len(formato):
            ch = formato[i]
            if ch == '%' and i + 1 < len(formato) and formato[i + 1] in 'dc':
                conversion = formato[i + 1]
                i += 2
                if conversion == 'd':
                    self.saltar_espacios()
                    m = RX_ENTERO.match(self.texto, self.pos)
                    if not m:
                        sin_entrada = self.agotada()
                        break
                    valores[leidos] = entero32(int(m.group()))
                    self.pos = m.end()
                else:                          # %c lee un carácter cualquiera, incluso un espacio
                    if self.agotada():
                        sin_entrada = True
                        break
                    valores[leidos] = ord(self.texto[self.pos])
                    self.pos += 1
                leidos += 1
            elif ch.isspace():                 # un espacio en el formato salta todos los espacios
                self.saltar_espacios()
                i += 1
            else:                              # cualquier otro carácter debe coincidir literalmente
                literal, avance = ('%', 2) if formato.startswith('%%', i) else (ch, 1)
                if self.agotada() or self.texto[self.pos] != literal:
                    sin_entrada = self.agotada()
                    break
                self.pos += 1
                i += avance
        return valores, (-1 if leidos == 0 and sin_entrada else leidos)


# códigos numéricos, para no comparar cadenas en cada paso del bucle principal
(HALT, PUSH, LOAD, STORE, GLOAD, GSTORE, NOT, NEG, CHAR, JMP, JZ, CALL, RET, ALLOC, LOADI, STOREI, SCANF, ENTER,
 PRINTF) = (OPCODES.index(op) for op in ('HALT', 'PUSH', 'LOAD', 'STORE', 'GLOAD', 'GSTORE', 'NOT', 'NEG', 'CHAR',
                                         'JMP', 'JZ', 'CALL', 'RET', 'ALLOC', 'LOADI', 'STOREI', 'SCANF', 'ENTER',
                                         'PRINTF'))
BINARIAS = {OPCODES.index(op): OPERACIONES[simbolo] for op, simbolo in SIMBOLO_BINARIO.items()}
DIVISIONES = (OPCODES.index('DIV'), OPCODES.index('MOD'))


class MaquinaVirtual:
    """Ejecuta el programa por tandas: `avanzar(n)` corre hasta n instrucciones y
    devuelve el resultado si el programa terminó, o None si todavía sigue.

    Ejecutar por tandas permite que la interfaz gráfica intercale la ejecución
    con sus propios eventos, sin hilos, y que la detenga simplemente dejando
    de llamar a `avanzar`.
    """

    def __init__(self, programa: Ensamblado, entrada: str = '', limite_pasos: int = LIMITE_PASOS):
        self.programa = programa
        self.limite_pasos = limite_pasos
        self.pasos = 0
        self.pc = 0
        self.pila: List[int] = []
        self.marcos: List[tuple] = []    # (dirección de retorno, locales del llamador, tamaño de la memoria)
        self.globales = [0] * programa.n_globales
        self.locales: List[int] = []
        self.memoria: List[int] = []
        self.stdin = Entrada(entrada)
        self.salida: List[str] = []
        self.resultado: Optional[Ejecucion] = None

    def ejecutar(self) -> Ejecucion:
        """Ejecuta hasta que el programa termine (o se pase del límite de pasos)."""
        while self.resultado is None:
            self.avanzar(1 << 20)
        return self.resultado

    def avanzar(self, max_pasos: int) -> Optional[Ejecucion]:
        if self.resultado is not None:
            return self.resultado
        try:
            terminado = self._correr(min(max_pasos, self.limite_pasos - self.pasos))
            if terminado:
                pila = self.pila
                self.resultado = Ejecucion(''.join(self.salida), codigo_salida=pila.pop() if pila else 0)
            elif self.pasos >= self.limite_pasos:
                raise ErrorEjecucion('límite de pasos excedido (¿bucle infinito?)')
        except ErrorEjecucion as ex:
            self.resultado = Ejecucion(''.join(self.salida), error=str(ex))
        except Exception as ex:   # fallo del compilador: no se culpa al programa
            self.resultado = Ejecucion(''.join(self.salida), error=f'{type(ex).__name__}: {ex}',
                                       error_interno=True)
        return self.resultado

    def _correr(self, n: int) -> bool:
        """Ejecuta hasta n instrucciones; devuelve True si llegó a HALT."""
        # alias locales: en el bucle principal son bastante más rápidos que los atributos
        b, pila, memoria, globales, marcos = self.programa.codigo, self.pila, self.memoria, self.globales, self.marcos
        push, pop = pila.append, pila.pop
        pc, locales = self.pc, self.locales
        cadenas = self.programa.cadenas
        hechos = 0

        def sacar_args(k: int) -> List[int]:
            args = pila[len(pila) - k:]
            del pila[len(pila) - k:]
            return args

        def celda(base: int, i: int) -> int:
            """Posición en la memoria de base[i], comprobando que i esté dentro del arreglo."""
            tamano = memoria[base - 1]
            if not 0 <= i < tamano:
                raise ErrorEjecucion(f'índice {i} fuera del arreglo (tamaño {tamano}, '
                                     f'índices válidos 0 a {tamano - 1})')
            return base + i

        try:
            while hechos < n:
                hechos += 1
                op = b[pc]
                pc += 1
                # las instrucciones más frecuentes van primero
                if op == LOAD:
                    push(locales[b[pc]])
                    pc += 1
                elif op == STORE:
                    locales[b[pc]] = pop()
                    pc += 1
                elif op == PUSH:
                    push(entero32(b[pc] | b[pc + 1] << 8 | b[pc + 2] << 16 | b[pc + 3] << 24))
                    pc += 4
                elif op in BINARIAS:
                    y = pop()
                    x = pop()
                    if y == 0 and op in DIVISIONES:
                        raise ErrorEjecucion('división entre cero')
                    push(BINARIAS[op](x, y))
                elif op == JZ:
                    if pop():
                        pc += 2
                    else:
                        pc = b[pc] | b[pc + 1] << 8
                elif op == JMP:
                    pc = b[pc] | b[pc + 1] << 8
                elif op == LOADI:
                    i = pop()
                    push(memoria[celda(pop(), i)])
                elif op == STOREI:
                    v = pop()
                    i = pop()
                    memoria[celda(pop(), i)] = v
                elif op == GLOAD:
                    push(globales[b[pc]])
                    pc += 1
                elif op == GSTORE:
                    globales[b[pc]] = pop()
                    pc += 1
                elif op == NOT:
                    push(int(not pop()))
                elif op == NEG:
                    push(entero32(-pop()))
                elif op == CHAR:
                    push(a_char(pop()))
                elif op == CALL:
                    destino, k = b[pc] | b[pc + 1] << 8, b[pc + 2]
                    args = sacar_args(k)
                    marcos.append((pc + 3, locales, len(memoria)))
                    locales, pc = args, destino
                elif op == RET:
                    v = pop()
                    pc, locales, fin_memoria = marcos.pop()
                    del memoria[fin_memoria:]        # libera los arreglos locales de la función
                    push(v)
                elif op == ENTER:
                    locales.extend([0] * (b[pc] - len(locales)))
                    pc += 1
                elif op == ALLOC:
                    tamano = b[pc] | b[pc + 1] << 8
                    pc += 2
                    if len(memoria) + tamano + 1 > LIMITE_MEMORIA:
                        raise ErrorEjecucion('memoria agotada: demasiados arreglos o arreglos muy grandes')
                    memoria.append(tamano)
                    push(len(memoria))               # dirección del primer elemento
                    memoria.extend([0] * tamano)
                elif op == PRINTF:
                    i, k = b[pc], b[pc + 1]
                    pc += 2
                    self.salida.append(formatear_printf(cadenas[i], sacar_args(k)))
                elif op == SCANF:
                    i, k = b[pc], b[pc + 1]
                    pc += 2
                    valores, leidos = self.stdin.scanf(cadenas[i], sacar_args(k))
                    pila.extend(valores)
                    push(leidos)
                elif op == HALT:
                    return True
                else:
                    raise AssertionError(f'código de operación sin implementar: {op}')
            return False
        finally:
            self.pc, self.locales = pc, locales
            self.pasos += hechos


def ejecutar(programa: Ensamblado, entrada: str = '', limite_pasos: int = LIMITE_PASOS) -> Ejecucion:
    """Ejecuta el programa completo de una vez."""
    return MaquinaVirtual(programa, entrada, limite_pasos).ejecutar()
