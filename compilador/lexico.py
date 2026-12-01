"""Fase 1: análisis léxico. Convierte el texto fuente en una lista de tokens."""
from __future__ import annotations

import re
from typing import List, Optional

from .comun import PALABRAS_RESERVADAS, Diagnosticos, Token

FASE = 'léxico'

OPERADORES_DOBLES = ('==', '!=', '<=', '>=', '&&', '||', '++', '--', '+=', '-=', '*=', '/=')
OPERADORES_SIMPLES = '-+*/%<>=!(){};,[]&'

RX_COMENTARIO = re.compile(r'//.*|/\*[\s\S]*?\*/')
RX_IDENTIFICADOR = re.compile(r'[A-Za-z_]\w*')
RX_NUMERO = re.compile(r'0[xX][0-9a-fA-F]+|\d+')
RX_CARACTER = re.compile(r"'(\\.|[^'\\])'")
RX_CADENA = re.compile(r'"(?:\\.|[^"\\\n])*"')
RX_PALABRA = re.compile(r'\w+')

ESCAPES = {'n': '\n', 't': '\t', 'r': '\r', '0': '\0'}


def desescapar(texto: str) -> str:
    """Traduce las secuencias de escape de C (\\n, \\t, ...) a sus caracteres."""
    return re.sub(r'\\(.)', lambda m: ESCAPES.get(m.group(1), m.group(1)), texto)


class AnalizadorLexico:
    def __init__(self, fuente: str, diag: Diagnosticos):
        self.fuente = fuente
        self.diag = diag
        self.i = 0          # posición en el texto
        self.linea = 1
        self.columna = 1

    # ----------------------------------------------------------- utilidades
    def _avanzar(self, n: int) -> None:
        for _ in range(n):
            if self.fuente[self.i] == '\n':
                self.linea += 1
                self.columna = 1
            else:
                self.columna += 1
            self.i += 1

    def _saltar_linea(self) -> None:
        fin = self.fuente.find('\n', self.i)
        self._avanzar((len(self.fuente) if fin < 0 else fin) - self.i)

    def _error(self, mensaje: str, longitud: int = 1) -> None:
        self.diag.error(FASE, Token('x', '', self.linea, self.columna, longitud), mensaje)

    def _al_inicio_de_linea(self) -> bool:
        inicio = self.fuente.rfind('\n', 0, self.i) + 1
        return not self.fuente[inicio:self.i].strip()

    # ----------------------------------------------------------- análisis
    def analizar(self) -> List[Token]:
        tokens = []
        fuente, n = self.fuente, len(self.fuente)
        while self.i < n:
            if fuente[self.i].isspace():
                self._avanzar(1)
                continue
            m = RX_COMENTARIO.match(fuente, self.i)
            if m:
                self._avanzar(m.end() - self.i)
                continue
            if fuente.startswith('/*', self.i):
                self._error('comentario /* sin cerrar', 2)
                self._avanzar(n - self.i)
                continue
            if fuente[self.i] == '#' and self._al_inicio_de_linea():
                self._saltar_linea()     # directiva del preprocesador: se ignora
                continue
            token = self._token()
            if token:
                tokens.append(token)
                self._avanzar(token.longitud)
        tokens.append(Token('eof', 'fin de archivo', self.linea, self.columna, 1))
        return tokens

    def _token(self) -> Optional[Token]:
        """Reconoce el token en la posición actual. Si es inválido lo reporta,
        lo salta y devuelve None."""
        fuente, i = self.fuente, self.i
        ch = fuente[i]
        pos = (self.linea, self.columna)

        m = RX_IDENTIFICADOR.match(fuente, i)
        if m:
            texto = m.group()
            return Token('kw' if texto in PALABRAS_RESERVADAS else 'id', texto, *pos, len(texto))

        m = RX_NUMERO.match(fuente, i)
        if m:
            fin = m.end()
            if fin < len(fuente) and (fuente[fin].isalnum() or fuente[fin] == '_'):
                malo = RX_PALABRA.match(fuente, i).group()
                self._error(f"número mal formado '{malo}'", len(malo))
                self._avanzar(len(malo))
                return None
            texto = m.group()
            valor = int(texto, 16) if texto[:2].lower() == '0x' else int(texto)
            return Token('num', valor, *pos, len(texto))

        m = RX_CARACTER.match(fuente, i)
        if m:
            return Token('num', ord(desescapar(m.group(1))[0]), *pos, len(m.group()))

        if ch == '"':
            m = RX_CADENA.match(fuente, i)
            if not m:
                self._error('cadena sin cerrar')
                self._saltar_linea()
                return None
            return Token('str', desescapar(m.group()[1:-1]), *pos, len(m.group()))

        op = next((o for o in OPERADORES_DOBLES if fuente.startswith(o, i)), None)
        if op is None and ch in OPERADORES_SIMPLES:
            op = ch
        if op:
            return Token('op', op, *pos, len(op))

        self._error(f"carácter no válido '{ch}'")
        self._avanzar(1)
        return None


def analizar(fuente: str, diag: Diagnosticos) -> List[Token]:
    return AnalizadorLexico(fuente, diag).analizar()
