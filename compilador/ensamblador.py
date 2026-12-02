"""Fases 6 y 7: ensamblador de la máquina de pila y código máquina.

Formato de cada instrucción: 1 byte de código de operación seguido de sus
operandos en little-endian, según FORMATO:
    u8  -> 1 byte sin signo      (índice de variable, nº de argumentos)
    u16 -> 2 bytes sin signo     (dirección de salto)
    i32 -> 4 bytes con signo     (constante)
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, List, Union

from .comun import LimiteError
from .intermedio import CodigoIntermedio, Operando

OPCODES = ('HALT', 'PUSH', 'LOAD', 'STORE', 'GLOAD', 'GSTORE', 'ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'LT', 'GT',
           'LE', 'GE', 'EQ', 'NE', 'NOT', 'NEG', 'JMP', 'JZ', 'CALL', 'RET', 'PRINTF', 'ENTER',
           'CHAR',     # convierte el tope de la pila a 8 bits con signo
           'ALLOC',    # reserva un arreglo de n elementos y apila su dirección
           'LOADI',    # [dir, i]    -> [dir[i]]
           'STOREI',   # [dir, i, v] -> []        (dir[i] = v)
           'SCANF')    # lee de la entrada según un formato
CODIGO_OP = {op: i for i, op in enumerate(OPCODES)}

FORMATO = {'PUSH': ('i32',), 'LOAD': ('u8',), 'STORE': ('u8',), 'GLOAD': ('u8',), 'GSTORE': ('u8',),
           'ENTER': ('u8',), 'JMP': ('u16',), 'JZ': ('u16',), 'CALL': ('u16', 'u8'), 'PRINTF': ('u8', 'u8'),
           'ALLOC': ('u16',), 'SCANF': ('u8', 'u8')}
ANCHO = {'u8': 1, 'u16': 2, 'i32': 4}

OP_BINARIO = {'+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV', '%': 'MOD', '<': 'LT', '>': 'GT', '<=': 'LE',
              '>=': 'GE', '==': 'EQ', '!=': 'NE'}
OP_UNARIO = {'-': 'NEG', '!': 'NOT', '(char)': 'CHAR'}

MAX_LOCALES = 255          # ENTER guarda la cantidad en un u8
MAX_GLOBALES = 256         # índice u8
MAX_CADENAS = 256          # índice u8
MAX_ARGUMENTOS = 255       # u8
MAX_CODIGO = 0x10000       # las direcciones de salto son u16


def tamano(op: str) -> int:
    return 1 + sum(ANCHO[f] for f in FORMATO.get(op, ()))


def codificar(op: str, args: List[int]) -> List[int]:
    salida = [CODIGO_OP[op]]
    for formato, v in zip(FORMATO.get(op, ()), args):
        ancho = ANCHO[formato]
        if formato != 'i32' and not 0 <= v < 256 ** ancho:
            raise LimiteError(f'el operando {v} de {op} no cabe en {formato}')
        salida.extend((v >> (8 * k)) & 0xFF for k in range(ancho))
    return salida


@dataclass
class InstrMaquina:
    op: str
    args: List[Union[int, str]] = field(default_factory=list)   # str = etiqueta, se resuelve al final
    direccion: int = 0


@dataclass
class Ensamblado:
    texto: str              # listado de ensamblador
    hexdump: str            # volcado hexadecimal del código máquina
    codigo: bytes
    cadenas: List[str]
    n_globales: int


class Ensamblador:
    def __init__(self, ci: CodigoIntermedio):
        self.ci = ci
        self.globales = {g.uid: i for i, g in enumerate(ci.globales)}
        self.locales: Dict[str, int] = {}
        self.salida: List[Union[InstrMaquina, str]] = []     # str = definición de etiqueta

    def emitir(self, op: str, *args) -> None:
        self.salida.append(InstrMaquina(op, list(args)))

    def cargar(self, v: Operando) -> None:
        if isinstance(v, int):
            self.emitir('PUSH', v)
        elif v in self.globales:
            self.emitir('GLOAD', self.globales[v])
        else:
            self.emitir('LOAD', self.locales[v])

    def almacenar(self, d: str) -> None:
        if d in self.globales:
            self.emitir('GSTORE', self.globales[d])
        else:
            self.emitir('STORE', self.locales[d])

    def comprobar_limites(self) -> None:
        ci = self.ci
        if len(ci.globales) > MAX_GLOBALES:
            raise LimiteError(f'demasiadas variables globales: {len(ci.globales)} (máximo {MAX_GLOBALES})')
        if len(ci.cadenas) > MAX_CADENAS:
            raise LimiteError(f'demasiadas cadenas de formato distintas: {len(ci.cadenas)} (máximo {MAX_CADENAS})')
        for i in ci.instrucciones:
            if i.tipo in ('call', 'printf', 'scanf') and i.n > MAX_ARGUMENTOS:
                raise LimiteError(f'demasiados argumentos en una llamada: {i.n} (máximo {MAX_ARGUMENTOS})')

    def ranuras_locales(self, desde: int) -> Dict[str, int]:
        """Asigna una ranura a cada parámetro, variable local y temporal de la función."""
        func = self.ci.instrucciones[desde]
        ranuras = {p: n for n, p in enumerate(func.params)}
        for instr in self.ci.instrucciones[desde + 1:]:
            if instr.tipo == 'func':
                break
            for v in instr.operandos():
                if isinstance(v, str) and v not in self.globales and v not in ranuras:
                    ranuras[v] = len(ranuras)
        if len(ranuras) > MAX_LOCALES:
            raise LimiteError(f"la función '{func.nombre}' necesita {len(ranuras)} variables y temporales "
                              f'(máximo {MAX_LOCALES})')
        return ranuras

    def traducir(self) -> None:
        # arranque: inicializa las globales y llama a main
        for g in self.ci.globales:
            n = self.globales[g.uid]
            if g.tamano is None:
                self.emitir('PUSH', g.valor)
                self.emitir('GSTORE', n)
                continue
            self.emitir('ALLOC', g.tamano)
            self.emitir('GSTORE', n)
            for j, v in enumerate(g.elementos):
                if v != 0:                     # la memoria nueva ya está en 0
                    self.emitir('GLOAD', n)
                    self.emitir('PUSH', j)
                    self.emitir('PUSH', v)
                    self.emitir('STOREI')
        self.emitir('CALL', 'main', 0)
        self.emitir('HALT')
        for n, x in enumerate(self.ci.instrucciones):
            t = x.tipo
            if t == 'func':
                self.locales = self.ranuras_locales(n)
                self.salida.append(x.nombre)
                self.emitir('ENTER', len(self.locales))
            elif t == 'label':
                self.salida.append(x.etiqueta)
            elif t == 'goto':
                self.emitir('JMP', x.etiqueta)
            elif t == 'iffalse':
                self.cargar(x.a)
                self.emitir('JZ', x.etiqueta)
            elif t == 'iftrue':
                self.cargar(x.a)
                self.emitir('NOT')
                self.emitir('JZ', x.etiqueta)
            elif t == 'bin':
                self.cargar(x.a)
                self.cargar(x.b)
                self.emitir(OP_BINARIO[x.op])
                self.almacenar(x.d)
            elif t == 'un':
                self.cargar(x.a)
                self.emitir(OP_UNARIO[x.op])
                self.almacenar(x.d)
            elif t == 'mov':
                self.cargar(x.a)
                self.almacenar(x.d)
            elif t == 'param':
                self.cargar(x.a)
            elif t == 'call':
                self.emitir('CALL', x.nombre, x.n)
                self.almacenar(x.d)
            elif t == 'printf':
                self.emitir('PRINTF', x.cadena, x.n)
            elif t == 'scanf':
                # los 'param' previos apilaron los valores actuales; SCANF los
                # reemplaza por los leídos y apila encima cuántos leyó
                self.emitir('SCANF', x.cadena, x.n)
                self.almacenar(x.d)
                for r in reversed(x.resultados):
                    self.almacenar(r)
            elif t == 'alloc':
                self.emitir('ALLOC', x.n)
                self.almacenar(x.d)
            elif t == 'leeidx':
                self.cargar(x.a)
                self.cargar(x.b)
                self.emitir('LOADI')
                self.almacenar(x.d)
            elif t == 'escidx':
                self.cargar(x.d)
                self.cargar(x.a)
                self.cargar(x.b)
                self.emitir('STOREI')
            elif t == 'ret':
                self.cargar(x.a)
                self.emitir('RET')

    def ensamblar(self) -> Ensamblado:
        self.comprobar_limites()
        self.traducir()

        # 1ª pasada: direcciones de instrucciones y etiquetas
        direccion, etiquetas = 0, {}
        for x in self.salida:
            if isinstance(x, str):
                etiquetas[x] = direccion
            else:
                x.direccion = direccion
                direccion += tamano(x.op)
        if direccion > MAX_CODIGO:
            raise LimiteError(f'el código máquina ocupa {direccion} bytes '
                              f'(máximo {MAX_CODIGO}: los saltos son de 16 bits)')

        # 2ª pasada: codificación
        codigo, listado = [], []
        for x in self.salida:
            if isinstance(x, str):
                listado.append(f'{x}:')
                continue
            args = [etiquetas[v] if isinstance(v, str) else v for v in x.args]
            codigo.extend(codificar(x.op, args))
            listado.append(f"  {x.direccion:04X}  {x.op.ljust(7)}{', '.join(str(v) for v in x.args)}")

        texto = '\n'.join(listado)
        if self.ci.cadenas:
            texto += '\n\n' + '\n'.join(f'.str {i}, {json.dumps(s, ensure_ascii=False)}'
                                        for i, s in enumerate(self.ci.cadenas))
        return Ensamblado(texto, volcado_hex(codigo), bytes(codigo), self.ci.cadenas, len(self.ci.globales))


def volcado_hex(codigo: List[int]) -> str:
    filas = []
    for i in range(0, len(codigo), 16):
        fila = codigo[i:i + 16]
        hexa = ' '.join(f'{b:02X}' for b in fila).ljust(47)
        ascii_ = ''.join(chr(b) if 31 < b < 127 else '.' for b in fila)
        filas.append(f'{i:04X}: {hexa}  |{ascii_}|')
    return f'; {len(codigo)} bytes\n' + '\n'.join(filas)


def ensamblar(ci: CodigoIntermedio) -> Ensamblado:
    return Ensamblador(ci).ensamblar()
