"""Orquestación: ejecuta todas las fases y produce los archivos de cada una."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from . import ensamblador, intermedio, lexico, maquina, semantico, sintactico
from .arbol import a_dict
from .comun import INICIO, Diagnostico, Diagnosticos, LimiteError, Token


@dataclass(frozen=True)
class ArchivoGenerado:
    nombre: str
    lenguaje: str        # para el resaltado de sintaxis: '', 'json', 'tac', 'hex'
    descripcion: str


ARCHIVOS = (
    ArchivoGenerado('tokens.lex', '', 'Fase 1 · léxico: tabla de tokens'),
    ArchivoGenerado('ast.json', 'json', 'Fase 2 · sintáctico: árbol de sintaxis abstracta'),
    ArchivoGenerado('simbolos.sym', '', 'Fase 3 · semántico: tabla de símbolos'),
    ArchivoGenerado('programa.tac', 'tac', 'Fase 4 · código intermedio (3 direcciones)'),
    ArchivoGenerado('programa.opt.tac', 'tac', 'Fase 5 · código intermedio optimizado'),
    ArchivoGenerado('programa.asm', 'tac', 'Fase 6 · ensamblador (máquina de pila)'),
    ArchivoGenerado('programa.bin', 'hex', 'Fase 7 · código máquina (hexadecimal)'),
    ArchivoGenerado('salida.txt', '', 'Fase 8 · salida de la ejecución'),
    ArchivoGenerado('errores.log', '', 'Diagnósticos de todas las fases'),
)

NOMBRE_TOKEN = {'kw': 'RESERVADA', 'id': 'ID', 'num': 'NUMERO', 'str': 'CADENA', 'op': 'OPERADOR'}


@dataclass
class Resultado:
    archivos: Dict[str, str]             # nombre -> contenido, en el orden de ARCHIVOS
    diagnosticos: List[Diagnostico]
    error_ejecucion: bool = False

    @property
    def errores(self) -> int:
        return sum(1 for d in self.diagnosticos if d.es_error)

    @property
    def avisos(self) -> int:
        return len(self.diagnosticos) - self.errores


# ------------------------------------------------------------------ informes
def listado_tokens(tokens: List[Token]) -> str:
    def valor(t: Token) -> str:
        return json.dumps(t.valor, ensure_ascii=False) if t.tipo == 'str' else str(t.valor)
    return '\n'.join(f'{t.linea}:{t.columna}'.ljust(8) + NOMBRE_TOKEN[t.tipo].ljust(11) + valor(t)
                     for t in tokens if t.tipo != 'eof')


def tabla_simbolos(filas: List[tuple]) -> str:
    anchos = (11, 12, 11, 9, 4)
    return '\n'.join(['ÁMBITO     NOMBRE      TIPO       CLASE    LÍN'] +
                     [''.join(str(v).ljust(w) for v, w in zip(fila, anchos)) for fila in filas])


def registro_errores(diag: Diagnosticos) -> str:
    lineas = [f"[{d.fase}] {'ERROR' if d.es_error else 'AVISO'} línea {d.linea}:{d.columna}  {d.mensaje}"
              for d in diag.lista]
    resumen = f'{diag.n_errores} error(es), {diag.n_avisos} aviso(s)'
    return '\n'.join(lineas) + ('\n\n' if lineas else '') + resumen


# ----------------------------------------------------------------- compilar
def _ordenar(archivos: Dict[str, str]) -> Dict[str, str]:
    return {a.nombre: archivos[a.nombre] for a in ARCHIVOS if a.nombre in archivos}


def preparar(fuente: str, entrada: str = '') -> Tuple[Resultado, Optional[maquina.MaquinaVirtual]]:
    """Ejecuta las fases 1 a 7 y devuelve el resultado junto con la máquina virtual lista
    para ejecutar el programa (None si hubo errores). Cada fase se ejecuta solo si las
    anteriores no dieron errores. Lo que lea scanf sale de `entrada`."""
    diag = Diagnosticos()
    archivos: Dict[str, str] = {}
    vm = None

    tokens = lexico.analizar(fuente, diag)
    archivos['tokens.lex'] = listado_tokens(tokens)
    programa = sintactico.analizar(tokens, diag)

    if not diag.hay_errores:
        tabla = semantico.analizar(programa, diag)
        archivos['ast.json'] = json.dumps(a_dict(programa), indent=1, ensure_ascii=False)
        archivos['simbolos.sym'] = tabla_simbolos(tabla)

        if not diag.hay_errores:
            sin_optimizar = intermedio.generar(programa, optimizar=False)
            optimizado = intermedio.generar(programa, optimizar=True)
            archivos['programa.tac'] = intermedio.formatear(sin_optimizar)
            archivos['programa.opt.tac'] = intermedio.formatear(optimizado)
            try:
                ens = ensamblador.ensamblar(optimizado)
            except LimiteError as ex:
                diag.error('código', INICIO, str(ex))
            else:
                archivos['programa.asm'] = ens.texto
                archivos['programa.bin'] = ens.hexdump
                vm = maquina.MaquinaVirtual(ens, entrada)

    archivos['errores.log'] = registro_errores(diag)
    return Resultado(_ordenar(archivos), list(diag.lista)), vm


def completar(resultado: Resultado, ejecucion: maquina.Ejecucion) -> None:
    """Agrega al resultado la fase 8: la salida de la ejecución."""
    resultado.archivos['salida.txt'] = ejecucion.texto
    resultado.archivos = _ordenar(resultado.archivos)
    resultado.error_ejecucion = ejecucion.fallo


def compilar(fuente: str, entrada: str = '') -> Resultado:
    """Compila y ejecuta `fuente` de principio a fin."""
    resultado, vm = preparar(fuente, entrada)
    if vm is not None:
        completar(resultado, vm.ejecutar())
    return resultado
