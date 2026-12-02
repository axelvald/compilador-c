"""Fases 4 y 5: código intermedio de tres direcciones (TAC) y optimización.

Los operandos son `int` (constantes) o `str` (uid de variable o temporal).
Con `optimizar=True` se aplican, al vuelo:
  - plegado de constantes          (2 * 3  ->  6)
  - simplificaciones algebraicas   (x + 0  ->  x,  x * 1  ->  x)
  - eliminación de copias          ($t1 = a + b; x = $t1  ->  x = a + b)

Arreglos: una variable de arreglo guarda la dirección de su primer elemento
en la memoria de la máquina virtual. Los arreglos locales se reservan al
entrar a la función (`alloc`) y se liberan al salir de ella.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Iterator, List, Optional, Tuple, Union

from .arbol import (Asignacion, Binaria, Bloque, Continuar, Declaracion, Expresion, Funcion, Indice, ListaInicial,
                    Llamada, Mientras, Numero, Para, Posfijo, Programa, Retorno, Romper, Secuencia, Sentencia,
                    SentenciaExpr, Si, Simbolo, Unaria, Variable)
from .comun import OPERACIONES, a_char, entero32

# '$' y '.' no pueden aparecer en identificadores de C: así los nombres
# internos nunca chocan con variables ni funciones del usuario.
TEMPORAL = '$t'
ETIQUETA = '.L'
CONV_CHAR = '(char)'

Operando = Union[int, str]

OPERACIONES_UNARIAS = {'-': lambda a: entero32(-a), '!': lambda a: int(not a), CONV_CHAR: a_char}


@dataclass(eq=False)
class Instr:
    """Una instrucción de tres direcciones. Según `tipo` se usan unos campos u otros:

    func     nombre, params        |  label   etiqueta     |  goto    etiqueta
    iffalse  a, etiqueta           |  iftrue  a, etiqueta  |  ret     a
    bin      d = a op b            |  un      d = op a     |  mov     d = a
    param    a                     |  call    d = nombre(n args)
    printf   cadena (índice), n    |  scanf   d = nº leídos, resultados = valores leídos
    alloc    d = arreglo nuevo de n elementos
    leeidx   d = a[b]              |  escidx  d[a] = b
    """
    tipo: str
    d: Optional[str] = None
    a: Optional[Operando] = None
    b: Optional[Operando] = None
    op: Optional[str] = None
    etiqueta: Optional[str] = None
    nombre: Optional[str] = None
    params: List[str] = field(default_factory=list)
    n: int = 0
    cadena: int = 0
    resultados: List[str] = field(default_factory=list)

    def operandos(self) -> List[Operando]:
        return [x for x in (self.d, self.a, self.b) if x is not None] + self.resultados


@dataclass
class Global:
    uid: str
    valor: int = 0
    tamano: Optional[int] = None                         # None: variable simple
    elementos: List[int] = field(default_factory=list)    # valores iniciales de un arreglo


@dataclass
class CodigoIntermedio:
    instrucciones: List[Instr]
    cadenas: List[str]             # cadenas de formato de printf y scanf
    globales: List[Global]


def es_temporal(v: Operando) -> bool:
    return isinstance(v, str) and v.startswith(TEMPORAL)


# Un "lugar" donde se puede escribir: una variable o un elemento de arreglo.
Lugar = Tuple[Simbolo, Optional[Operando]]     # (símbolo, índice o None)


def arreglos_declarados(s: Optional[Sentencia]) -> Iterator[Declaracion]:
    """Todas las declaraciones de arreglos dentro de una sentencia (a cualquier profundidad)."""
    if isinstance(s, Declaracion):
        if s.es_arreglo:
            yield s
    elif isinstance(s, (Bloque, Secuencia)):
        for x in s.sentencias:
            yield from arreglos_declarados(x)
    elif isinstance(s, Si):
        yield from arreglos_declarados(s.entonces)
        yield from arreglos_declarados(s.sino)
    elif isinstance(s, Mientras):
        yield from arreglos_declarados(s.cuerpo)
    elif isinstance(s, Para):
        if isinstance(s.inicio, Secuencia):
            yield from arreglos_declarados(s.inicio)
        yield from arreglos_declarados(s.cuerpo)


class GeneradorIntermedio:
    def __init__(self, optimizar: bool):
        self.optimizar = optimizar
        self.codigo: List[Instr] = []
        self.cadenas: List[str] = []
        self.n_temporales = 0
        self.n_etiquetas = 0
        self.funcion: Optional[Funcion] = None
        self.bucles: List[Tuple[str, str]] = []      # (etiqueta de break, etiqueta de continue)

    # ----------------------------------------------------------- utilidades
    def emitir(self, instr: Instr) -> None:
        self.codigo.append(instr)

    def temporal(self) -> str:
        self.n_temporales += 1
        return f'{TEMPORAL}{self.n_temporales}'

    def etiqueta(self) -> str:
        self.n_etiquetas += 1
        return f'{ETIQUETA}{self.n_etiquetas}'

    def cadena(self, texto: str) -> int:
        if texto not in self.cadenas:
            self.cadenas.append(texto)
        return self.cadenas.index(texto)

    def binaria(self, op: str, a: Operando, b: Operando) -> Operando:
        if self.optimizar:
            if isinstance(a, int) and isinstance(b, int) and not (op in ('/', '%') and b == 0):
                return OPERACIONES[op](a, b)
            if (op in ('+', '-') and b == 0) or (op in ('*', '/') and b == 1):
                return a
            if (op == '+' and a == 0) or (op == '*' and a == 1):
                return b
        d = self.temporal()
        self.emitir(Instr('bin', d=d, a=a, op=op, b=b))
        return d

    def unaria(self, op: str, a: Operando) -> Operando:
        if self.optimizar and isinstance(a, int):
            return OPERACIONES_UNARIAS[op](a)
        d = self.temporal()
        self.emitir(Instr('un', d=d, op=op, a=a))
        return d

    def mover(self, destino: str, v: Operando) -> None:
        if v == destino:
            return
        ultima = self.codigo[-1] if self.codigo else None
        if (self.optimizar and ultima is not None and es_temporal(v) and ultima.d == v
                and ultima.tipo in ('bin', 'un', 'call', 'leeidx')):
            ultima.d = destino      # el temporal recién calculado se escribe directo en el destino
        else:
            self.emitir(Instr('mov', d=destino, a=v))

    # ------------------------------------------------- lugares (lado izq.)
    def lugar(self, destino: Union[Variable, Indice], fijar_indice: bool = False) -> Lugar:
        if isinstance(destino, Variable):
            return destino.simbolo, None
        indice = self.expresion(destino.indice)
        if fijar_indice and isinstance(indice, str) and not es_temporal(indice):
            # scanf("%d %d", &i, &a[i]): el índice se toma ANTES de leer i
            copia = self.temporal()
            self.emitir(Instr('mov', d=copia, a=indice))
            indice = copia
        return destino.arreglo.simbolo, indice

    def leer_lugar(self, lugar: Lugar) -> Operando:
        sim, indice = lugar
        if indice is None:
            return sim.uid
        d = self.temporal()
        self.emitir(Instr('leeidx', d=d, a=sim.uid, b=indice))
        return d

    def escribir_lugar(self, lugar: Lugar, v: Operando) -> Operando:
        """Guarda v (convirtiendo a 8 bits si es char) y devuelve el valor que quedó guardado."""
        sim, indice = lugar
        if sim.tipo == 'char':
            v = self.unaria(CONV_CHAR, v)
        if indice is None:
            self.mover(sim.uid, v)
            return sim.uid
        self.emitir(Instr('escidx', d=sim.uid, a=indice, b=v))
        return v

    # ---------------------------------------------------------- expresiones
    def expresion(self, x: Expresion) -> Operando:
        if isinstance(x, Numero):
            return x.valor
        if isinstance(x, Variable):
            return x.simbolo.uid           # en un arreglo: su dirección
        if isinstance(x, Indice):
            return self.leer_lugar(self.lugar(x))
        if isinstance(x, Unaria):
            return self.unaria(x.op, self.expresion(x.operando))
        if isinstance(x, Binaria):
            if x.op in ('&&', '||'):
                return self.logica(x)
            return self.binaria(x.op, self.expresion(x.izq), self.expresion(x.der))
        if isinstance(x, Asignacion):
            lugar = self.lugar(x.destino)
            v = self.expresion(x.valor)
            if x.op != '=':
                v = self.binaria(x.op[0], self.leer_lugar(lugar), v)
            return self.escribir_lugar(lugar, v)
        if isinstance(x, Posfijo):
            lugar = self.lugar(x.destino)
            actual = self.leer_lugar(lugar)
            if lugar[1] is None:            # variable: hay que copiar su valor antes de cambiarla
                anterior = self.temporal()
                self.emitir(Instr('mov', d=anterior, a=actual))
            else:                           # elemento: leer_lugar ya lo dejó en un temporal
                anterior = actual
            self.escribir_lugar(lugar, self.binaria(x.op[0], actual, 1))
            return anterior
        return self.llamada(x)

    def logica(self, x: Binaria) -> str:
        """&& y || con cortocircuito."""
        es_and = x.op == '&&'
        d, l_corto, l_fin = self.temporal(), self.etiqueta(), self.etiqueta()
        salto = 'iffalse' if es_and else 'iftrue'
        self.emitir(Instr(salto, a=self.expresion(x.izq), etiqueta=l_corto))
        self.emitir(Instr(salto, a=self.expresion(x.der), etiqueta=l_corto))
        self.emitir(Instr('mov', d=d, a=1 if es_and else 0))
        self.emitir(Instr('goto', etiqueta=l_fin))
        self.emitir(Instr('label', etiqueta=l_corto))
        self.emitir(Instr('mov', d=d, a=0 if es_and else 1))
        self.emitir(Instr('label', etiqueta=l_fin))
        return d

    def llamada(self, x: Llamada) -> Operando:
        if x.nombre == 'printf':
            formato = self.cadena(x.args[0].valor)
            args = [self.expresion(a) for a in x.args[1:]]
            for v in args:
                self.emitir(Instr('param', a=v))
            self.emitir(Instr('printf', cadena=formato, n=len(args)))
            return 0
        if x.nombre == 'scanf':
            return self.scanf(x)
        args = [self.expresion(a) for a in x.args]
        for v in args:
            self.emitir(Instr('param', a=v))
        d = self.temporal()
        self.emitir(Instr('call', d=d, nombre=x.nombre, n=len(args)))
        return d

    def scanf(self, x: Llamada) -> str:
        """scanf recibe el valor actual de cada destino (se conserva si la lectura falla)
        y devuelve los valores nuevos en temporales, que luego se guardan en su lugar."""
        formato = self.cadena(x.args[0].valor)
        lugares = [self.lugar(a.destino, fijar_indice=True) for a in x.args[1:]]
        actuales = [self.leer_lugar(lugar) for lugar in lugares]
        for v in actuales:
            self.emitir(Instr('param', a=v))
        resultados = [self.temporal() for _ in lugares]
        d = self.temporal()
        self.emitir(Instr('scanf', d=d, cadena=formato, n=len(lugares), resultados=resultados))
        for lugar, r in zip(lugares, resultados):
            self.escribir_lugar(lugar, r)
        return d

    def efecto(self, x: Expresion) -> None:
        """Evalúa una expresión cuyo valor se descarta (p. ej. `i++;`)."""
        if isinstance(x, Posfijo):          # no hace falta guardar el valor anterior
            lugar = self.lugar(x.destino)
            self.escribir_lugar(lugar, self.binaria(x.op[0], self.leer_lugar(lugar), 1))
        else:
            self.expresion(x)

    # ----------------------------------------------------------- sentencias
    def declaracion(self, s: Declaracion) -> None:
        sim = s.simbolo
        if not sim.arreglo:
            if s.inicial:
                self.escribir_lugar((sim, None), self.expresion(s.inicial))
            return
        if isinstance(s.inicial, ListaInicial):
            dados = s.inicial.elementos
            for j, e in enumerate(dados):
                self.escribir_lugar((sim, j), self.expresion(e))
            if self.bucles:
                # el arreglo se reservó una sola vez al entrar a la función: si la
                # declaración se repite en un bucle, el resto debe volver a ser 0
                for j in range(len(dados), sim.tamano):
                    self.escribir_lugar((sim, j), 0)

    def bucle(self, cond: Optional[Expresion], cuerpo: Sentencia, es_for: bool = False,
              paso: Optional[Expresion] = None) -> None:
        """while:  cond: ifFalse c goto fin; cuerpo; goto cond; fin:
        for:    igual, pero antes de volver ejecuta el paso; continue salta al paso."""
        l_cond = self.etiqueta()
        l_paso = self.etiqueta() if es_for else l_cond
        l_fin = self.etiqueta()
        self.emitir(Instr('label', etiqueta=l_cond))
        if cond is not None:
            self.emitir(Instr('iffalse', a=self.expresion(cond), etiqueta=l_fin))
        self.bucles.append((l_fin, l_paso))
        self.sentencia(cuerpo)
        self.bucles.pop()
        if es_for:
            self.emitir(Instr('label', etiqueta=l_paso))
            if paso is not None:
                self.efecto(paso)
        self.emitir(Instr('goto', etiqueta=l_cond))
        self.emitir(Instr('label', etiqueta=l_fin))

    def sentencia(self, s: Sentencia) -> None:
        if isinstance(s, (Bloque, Secuencia)):
            for x in s.sentencias:
                self.sentencia(x)
        elif isinstance(s, Declaracion):
            self.declaracion(s)
        elif isinstance(s, SentenciaExpr):
            self.efecto(s.expr)
        elif isinstance(s, Si):
            cond = self.expresion(s.cond)
            l_sino = self.etiqueta()
            self.emitir(Instr('iffalse', a=cond, etiqueta=l_sino))
            self.sentencia(s.entonces)
            if s.sino:
                l_fin = self.etiqueta()
                self.emitir(Instr('goto', etiqueta=l_fin))
                self.emitir(Instr('label', etiqueta=l_sino))
                self.sentencia(s.sino)
                self.emitir(Instr('label', etiqueta=l_fin))
            else:
                self.emitir(Instr('label', etiqueta=l_sino))
        elif isinstance(s, Mientras):
            self.bucle(s.cond, s.cuerpo)
        elif isinstance(s, Para):
            if isinstance(s.inicio, Secuencia):
                self.sentencia(s.inicio)
            elif s.inicio:
                self.efecto(s.inicio)
            self.bucle(s.cond, s.cuerpo, es_for=True, paso=s.paso)
        elif isinstance(s, Romper):
            self.emitir(Instr('goto', etiqueta=self.bucles[-1][0]))
        elif isinstance(s, Continuar):
            self.emitir(Instr('goto', etiqueta=self.bucles[-1][1]))
        elif isinstance(s, Retorno):
            v = self.expresion(s.valor) if s.valor else 0
            if s.valor and self.funcion.tipo == 'char':
                v = self.unaria(CONV_CHAR, v)
            self.emitir(Instr('ret', a=v))

    # ------------------------------------------------------------- programa
    def generar(self, programa: Programa) -> CodigoIntermedio:
        for d in programa:
            if isinstance(d, Funcion):
                self.funcion = d
                self.n_temporales = 0
                self.emitir(Instr('func', nombre=d.nombre, params=[p.simbolo.uid for p in d.params]))
                for decl in arreglos_declarados(d.cuerpo):
                    self.emitir(Instr('alloc', d=decl.simbolo.uid, n=decl.simbolo.tamano))
                for p in d.params:
                    if p.tipo == 'char' and not p.es_arreglo:   # el argumento se convierte al tipo del parámetro
                        self.escribir_lugar((p.simbolo, None), p.simbolo.uid)
                for s in d.cuerpo.sentencias:
                    self.sentencia(s)
                self.emitir(Instr('ret', a=0))
        globales = []
        for d in programa:
            if isinstance(d, Declaracion):
                sim = d.simbolo
                globales.append(Global(sim.uid, sim.valor_inicial, sim.tamano if sim.arreglo else None,
                                       list(sim.elementos)))
        return CodigoIntermedio(self.codigo, self.cadenas, globales)


def generar(programa: Programa, optimizar: bool) -> CodigoIntermedio:
    return GeneradorIntermedio(optimizar).generar(programa)


# ---------------------------------------------------------------- formato
def formatear(codigo: CodigoIntermedio) -> str:
    """Representación textual del código de tres direcciones."""
    def texto_cadena(i: int) -> str:
        return json.dumps(codigo.cadenas[i], ensure_ascii=False)

    def linea(i: Instr) -> str:
        t = i.tipo
        if t == 'func':
            return f"\nfunc {i.nombre}({', '.join(i.params)}):"
        if t == 'label':
            return f'{i.etiqueta}:'
        if t == 'goto':
            return f'  goto {i.etiqueta}'
        if t == 'iffalse':
            return f'  ifFalse {i.a} goto {i.etiqueta}'
        if t == 'iftrue':
            return f'  if {i.a} goto {i.etiqueta}'
        if t == 'bin':
            return f'  {i.d} = {i.a} {i.op} {i.b}'
        if t == 'un':
            return f'  {i.d} = {i.op}{i.a}'
        if t == 'mov':
            return f'  {i.d} = {i.a}'
        if t == 'param':
            return f'  param {i.a}'
        if t == 'call':
            return f'  {i.d} = call {i.nombre}, {i.n}'
        if t == 'printf':
            return f'  printf {texto_cadena(i.cadena)}, {i.n}'
        if t == 'scanf':
            return f"  {i.d} = scanf {texto_cadena(i.cadena)}, {i.n} -> {', '.join(i.resultados)}"
        if t == 'alloc':
            return f'  {i.d} = alloc {i.n}'
        if t == 'leeidx':
            return f'  {i.d} = {i.a}[{i.b}]'
        if t == 'escidx':
            return f'  {i.d}[{i.a}] = {i.b}'
        if t == 'ret':
            return f'  return {i.a}'
        raise ValueError(f'instrucción desconocida: {t}')

    def linea_global(g: Global) -> str:
        if g.tamano is None:
            return f'global {g.uid} = {g.valor}'
        valores = f" = {{{', '.join(map(str, g.elementos))}}}" if g.elementos else ''
        return f'global {g.uid}[{g.tamano}]{valores}'

    lineas = [linea_global(g) for g in codigo.globales]
    lineas += [linea(i) for i in codigo.instrucciones]
    return '\n'.join(lineas)
