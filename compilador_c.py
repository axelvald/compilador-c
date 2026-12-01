#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mini compilador de C (escrito en Python, interfaz con tkinter)

Fases:  léxico -> sintáctico (AST) -> semántico (símbolos y tipos) -> código
        intermedio (3 direcciones) -> optimización -> ensamblador de máquina de
        pila -> código máquina (bytes) -> ejecución en una máquina virtual.

Uso:
    python compilador_c.py                      # abre la interfaz gráfica
    python compilador_c.py programa.c           # abre la GUI con ese archivo
    python compilador_c.py programa.c -o salida # modo consola: genera los archivos en 'salida/'
"""
import re
import os
import sys
import json
import argparse
from bisect import bisect_right

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from tkinter import font as tkfont
except ImportError:          # el núcleo del compilador funciona sin tkinter
    tk = None

# ======================================================================
#  UTILIDADES
# ======================================================================
KW = {'int', 'void', 'char', 'if', 'else', 'while', 'for', 'return'}
OPS2 = ['==', '!=', '<=', '>=', '&&', '||', '++', '--', '+=', '-=', '*=', '/=']
RX_CM = re.compile(r'//.*|/\*[\s\S]*?\*/|#.*')
RX_ID = re.compile(r'[A-Za-z_]\w*')
RX_NUM = re.compile(r'0[xX][0-9a-fA-F]+|\d+')
RX_CH = re.compile(r"'(\\.|[^'\\])'")
RX_STR = re.compile(r'"(?:\\.|[^"\\\n])*"')


def wrap(x):
    """Entero de 32 bits con signo."""
    return (x + 2 ** 31) % 2 ** 32 - 2 ** 31


def cdiv(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def cmod(a, b):
    return a - b * cdiv(a, b)


def unesc(s):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t', 'r': '\r', '0': '\0'}.get(m.group(1), m.group(1)), s)


def esnum(a):
    return re.fullmatch(r'-?\d+', a) is not None


def limpiar(x):
    if isinstance(x, dict):
        return {k: limpiar(v) for k, v in x.items() if k not in ('at', 'sym')}
    if isinstance(x, list):
        return [limpiar(v) for v in x]
    return x


class Tok:
    __slots__ = ('t', 'v', 'l', 'c', 'n')

    def __init__(self, t, v, l, c, n):
        self.t, self.v, self.l, self.c, self.n = t, v, l, c, n


class PE(Exception):
    pass


# ======================================================================
#  ANALIZADOR SINTÁCTICO (descenso recursivo -> AST con diccionarios)
# ======================================================================
class Parser:
    LV = [['||'], ['&&'], ['==', '!='], ['<', '>', '<=', '>='], ['+', '-'], ['*', '/', '%']]

    def __init__(s, T, diag):
        s.T, s.p, s.diag = T, 0, diag

    def cur(s):
        return s.T[s.p]

    def nx(s):
        t = s.T[s.p]
        s.p += 1
        return t

    def is_(s, v):
        t = s.T[s.p]
        return t.v == v and t.t in ('op', 'kw')

    def bad(s, m, t=None):
        s.diag('sintáctico', 'e', t or s.cur(), m)
        raise PE()

    def eat(s, v):
        if s.is_(v):
            return s.nx()
        s.bad(f"se esperaba '{v}' pero se encontró '{s.cur().v}'", s.T[s.p - 1] if v == ';' and s.p > 0 else s.cur())

    def ty(s):
        return s.cur().t == 'kw' and s.cur().v in ('int', 'void', 'char')

    def ident(s):
        if s.cur().t == 'id':
            return s.nx()
        s.bad(f"se esperaba un identificador pero se encontró '{s.cur().v}'")

    def sync(s):
        p0 = s.p
        while s.cur().t != 'eof' and not s.is_(';') and not s.is_('}'):
            s.p += 1
        if s.is_(';'):
            s.p += 1
        if s.p == p0 and s.cur().t != 'eof' and not s.is_('}'):
            s.p += 1

    # ---- expresiones ----
    def prim(s):
        t = s.cur()
        if t.t == 'num':
            s.p += 1
            return {'k': 'num', 'v': t.v, 'at': t}
        if t.t == 'str':
            s.p += 1
            return {'k': 'str', 'v': t.v, 'at': t}
        if t.t == 'id':
            s.p += 1
            if s.is_('('):
                s.p += 1
                a = []
                if not s.is_(')'):
                    while True:
                        a.append(s.ex())
                        if s.is_(','):
                            s.p += 1
                        else:
                            break
                s.eat(')')
                return {'k': 'call', 'name': t.v, 'args': a, 'at': t}
            if s.is_('++') or s.is_('--'):
                o = s.nx().v
                return {'k': 'asg', 'op': o[0] + '=', 't': {'k': 'var', 'name': t.v, 'at': t},
                        'e': {'k': 'num', 'v': 1, 'at': t}, 'at': t}
            return {'k': 'var', 'name': t.v, 'at': t}
        if s.is_('('):
            s.p += 1
            e = s.ex()
            s.eat(')')
            return e
        s.bad(f"expresión inesperada '{t.v}'")

    def un(s):
        if s.is_('-') or s.is_('!') or s.is_('+'):
            t = s.nx()
            e = s.un()
            return e if t.v == '+' else {'k': 'un', 'op': t.v, 'e': e, 'at': t}
        return s.prim()

    def bin(s, i):
        if i == len(s.LV):
            return s.un()
        l = s.bin(i + 1)
        while any(s.is_(v) for v in s.LV[i]):
            t = s.nx()
            l = {'k': 'bin', 'op': t.v, 'l': l, 'r': s.bin(i + 1), 'at': t}
        return l

    def ex(s):
        l = s.bin(0)
        if any(s.is_(v) for v in ('=', '+=', '-=', '*=', '/=')):
            t = s.nx()
            if l['k'] != 'var':
                s.bad('el lado izquierdo de la asignación debe ser una variable', l['at'])
            return {'k': 'asg', 'op': t.v, 't': l, 'e': s.ex(), 'at': t}
        return l

    # ---- sentencias ----
    def decl(s, g):
        tp = s.nx().v
        r = []
        while True:
            t = s.ident()
            init = None
            if s.is_('='):
                s.p += 1
                init = s.ex()
            r.append({'k': 'gvar' if g else 'decl', 'type': tp, 'name': t.v, 'init': init, 'at': t})
            if s.is_(','):
                s.p += 1
            else:
                break
        s.eat(';')
        return r

    def stmt(s):
        t = s.cur()
        if s.is_('{'):
            return s.blk()
        if s.ty():
            d = s.decl(False)
            return d[0] if len(d) == 1 else {'k': 'seq', 'body': d}
        if s.is_('if'):
            s.p += 1
            s.eat('(')
            c = s.ex()
            s.eat(')')
            th = s.stmt()
            el = None
            if s.is_('else'):
                s.p += 1
                el = s.stmt()
            return {'k': 'if', 'c': c, 'th': th, 'el': el, 'at': t}
        if s.is_('while'):
            s.p += 1
            s.eat('(')
            c = s.ex()
            s.eat(')')
            return {'k': 'while', 'c': c, 'b': s.stmt(), 'at': t}
        if s.is_('for'):
            s.p += 1
            s.eat('(')
            i = c = st = None
            if s.ty():
                i = {'k': 'seq', 'body': s.decl(False)}
            elif not s.is_(';'):
                i = s.ex()
                s.eat(';')
            else:
                s.eat(';')
            if not s.is_(';'):
                c = s.ex()
            s.eat(';')
            if not s.is_(')'):
                st = s.ex()
            s.eat(')')
            return {'k': 'for', 'i': i, 'c': c, 's': st, 'b': s.stmt(), 'at': t}
        if s.is_('return'):
            s.p += 1
            e = None if s.is_(';') else s.ex()
            s.eat(';')
            return {'k': 'ret', 'e': e, 'at': t}
        e = s.ex()
        s.eat(';')
        return {'k': 'expr', 'e': e, 'at': t}

    def blk(s):
        t = s.eat('{')
        b = []
        while not s.is_('}') and s.cur().t != 'eof':
            try:
                b.append(s.stmt())
            except PE:
                s.sync()
        if s.is_('}'):
            s.p += 1
        else:
            s.diag('sintáctico', 'e', s.T[s.p - 1], "falta '}' para cerrar el bloque")
        return {'k': 'block', 'body': b, 'at': t}

    def top(s):
        out = []
        while s.cur().t != 'eof':
            try:
                if not s.ty():
                    s.bad(f"se esperaba un tipo (int, void, char) pero se encontró '{s.cur().v}'")
                if s.T[s.p + 1].t == 'id' and s.T[s.p + 2].v == '(' and s.T[s.p + 2].t == 'op':
                    tp = s.nx().v
                    t = s.nx()
                    s.p += 1
                    ps = []
                    if s.is_('void') and s.T[s.p + 1].v == ')':
                        s.p += 1
                    elif not s.is_(')'):
                        while True:
                            if not s.ty():
                                s.bad('se esperaba el tipo del parámetro')
                            pt = s.nx().v
                            pn = s.ident()
                            ps.append({'type': pt, 'name': pn.v, 'at': pn})
                            if s.is_(','):
                                s.p += 1
                            else:
                                break
                    s.eat(')')
                    out.append({'k': 'func', 'type': tp, 'name': t.v, 'params': ps, 'body': s.blk(), 'at': t})
                else:
                    out.extend(s.decl(True))
            except PE:
                p0 = s.p
                s.sync()
                if s.p == p0 and s.cur().t != 'eof':
                    s.p += 1
        return out


# ======================================================================
#  COMPILADOR
# ======================================================================
OPC = 'HALT PUSH LOAD STORE GLOAD GSTORE ADD SUB MUL DIV MOD LT GT LE GE EQ NE NOT NEG JMP JZ CALL RET PRINTF ENTER'.split()
SZ = {'PUSH': 5, 'LOAD': 2, 'STORE': 2, 'GLOAD': 2, 'GSTORE': 2, 'JMP': 3, 'JZ': 3, 'CALL': 4, 'PRINTF': 3, 'ENTER': 2}
BO = {'+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV', '%': 'MOD', '<': 'LT', '>': 'GT', '<=': 'LE', '>=': 'GE',
      '==': 'EQ', '!=': 'NE'}


def _div(x, y):
    if y == 0:
        raise ZeroDivisionError('división entre cero')
    return wrap(cdiv(x, y))


def _mod(x, y):
    if y == 0:
        raise ZeroDivisionError('división entre cero')
    return wrap(cmod(x, y))


VMOPS = {'ADD': lambda x, y: wrap(x + y), 'SUB': lambda x, y: wrap(x - y), 'MUL': lambda x, y: wrap(x * y),
         'DIV': _div, 'MOD': _mod, 'LT': lambda x, y: int(x < y), 'GT': lambda x, y: int(x > y),
         'LE': lambda x, y: int(x <= y), 'GE': lambda x, y: int(x >= y), 'EQ': lambda x, y: int(x == y),
         'NE': lambda x, y: int(x != y)}

ARCHIVOS = [
    ('tokens.lex', '', 'Fase 1 · léxico: tabla de tokens'),
    ('ast.json', 'json', 'Fase 2 · sintáctico: árbol de sintaxis abstracta'),
    ('simbolos.sym', '', 'Fase 3 · semántico: tabla de símbolos'),
    ('programa.tac', 'tac', 'Fase 4 · código intermedio (3 direcciones)'),
    ('programa.opt.tac', 'tac', 'Fase 5 · código intermedio optimizado'),
    ('programa.asm', 'tac', 'Fase 6 · ensamblador (máquina de pila)'),
    ('programa.bin', 'hex', 'Fase 7 · código máquina (hexadecimal)'),
    ('salida.txt', '', 'Fase 8 · salida de la ejecución'),
    ('errores.log', '', 'Diagnósticos de todas las fases'),
]


class Compilador:
    def __init__(self):
        self.D = []

    def diag(self, ph, sev, t, msg):
        self.D.append({'ph': ph, 'sev': sev, 'l': t.l, 'c': t.c, 'len': t.n or 1, 'msg': msg})

    # ------------------------------------------------------------ léxico
    def lex(self, s):
        T = []
        i, l, c, N = 0, 1, 1, len(s)

        def adv(k):
            nonlocal i, l, c
            for _ in range(k):
                if s[i] == '\n':
                    l += 1
                    c = 1
                else:
                    c += 1
                i += 1

        while i < N:
            ch = s[i]
            if ch.isspace():
                adv(1)
                continue
            m = RX_CM.match(s, i)
            if m:
                adv(len(m.group()))
                continue
            tl, tc = l, c
            m = RX_ID.match(s, i)
            if m:
                t = Tok('kw' if m.group() in KW else 'id', m.group(), tl, tc, len(m.group()))
            elif (m := RX_NUM.match(s, i)):
                g = m.group()
                t = Tok('num', int(g, 16) if g[:2].lower() == '0x' else int(g), tl, tc, len(g))
            elif (m := RX_CH.match(s, i)):
                t = Tok('num', ord(unesc(m.group(1))[0]), tl, tc, len(m.group()))
            elif ch == '"':
                m = RX_STR.match(s, i)
                if not m:
                    self.diag('léxico', 'e', Tok('x', '', l, c, 1), 'cadena sin cerrar')
                    k = s.find('\n', i)
                    adv((N if k < 0 else k) - i)
                    continue
                t = Tok('str', unesc(m.group()[1:-1]), tl, tc, len(m.group()))
            else:
                o = next((o for o in OPS2 if s.startswith(o, i)), None) or (ch if ch in '-+*/%<>=!(){};,' else None)
                if not o:
                    self.diag('léxico', 'e', Tok('x', '', l, c, 1), f"carácter no válido '{ch}'")
                    adv(1)
                    continue
                t = Tok('op', o, tl, tc, len(o))
            T.append(t)
            adv(t.n)
        T.append(Tok('eof', 'fin de archivo', l, c, 1))
        return T

    # ---------------------------------------------------------- semántico
    def sem(self, P):
        fn = {'printf': {'type': 'int', 'n': -1}}
        G, sy, gn = {}, [], set()
        sc, cf, used, hasRet = [G], None, gn, False

        def E(t, m):
            self.diag('semántico', 'e', t, m)

        def W(t, m):
            self.diag('semántico', 'w', t, m)

        def look(n):
            for S in reversed(sc):
                if n in S:
                    return S[n]
            return None

        def declare(d, kind, init):
            S = sc[-1]
            if d['type'] == 'void':
                E(d['at'], f"'{d['name']}' no puede ser de tipo void")
            if d['name'] in S:
                E(d['at'], f"redeclaración de '{d['name']}' en el mismo ámbito")
            u, k = d['name'], 0
            while u in used:
                k += 1
                u = f"{d['name']}.{k}"
            used.add(u)
            s = {'name': d['name'], 'uid': u, 'kind': kind, 'init': init, 'type': d['type']}
            S[d['name']] = s
            d['sym'] = s
            sy.append(['global' if kind == 'global' else cf['name'], d['name'], d['type'], kind, d['at'].l])
            return s

        def need(e):
            t = ex(e)
            if t == 'void':
                E(e['at'], 'no se puede usar un valor void en una expresión')
            return t

        def ex(e):
            k = e['k']
            if k == 'num':
                e['ty'] = 'int'
                return 'int'
            if k == 'str':
                E(e['at'], 'las cadenas solo pueden usarse como primer argumento de printf')
                return 'int'
            if k == 'var':
                s = look(e['name'])
                if not s:
                    E(e['at'], f"variable '{e['name']}' no declarada")
                    return 'int'
                e['sym'] = s
                if not s['init'] and s['kind'] == 'local':
                    W(e['at'], f"'{e['name']}' se usa sin haberse inicializado")
                e['ty'] = s['type']
                return s['type']
            if k == 'un':
                need(e['e'])
                e['ty'] = 'int'
                return 'int'
            if k == 'bin':
                need(e['l'])
                need(e['r'])
                if e['op'] in ('/', '%') and e['r']['k'] == 'num' and e['r']['v'] == 0:
                    E(e['r']['at'], 'división entre cero')
                e['ty'] = 'int'
                return 'int'
            if k == 'asg':
                need(e['e'])
                s = look(e['t']['name'])
                if not s:
                    E(e['t']['at'], f"variable '{e['t']['name']}' no declarada")
                else:
                    e['t']['sym'] = s
                    if e['op'] != '=' and not s['init'] and s['kind'] == 'local':
                        W(e['t']['at'], f"'{e['t']['name']}' se usa sin haberse inicializado")
                    s['init'] = True
                e['ty'] = 'int'
                return 'int'
            # llamada
            f = fn.get(e['name'])
            if not f:
                E(e['at'], f"función '{e['name']}' no declarada")
                for a in e['args']:
                    if a['k'] != 'str':
                        ex(a)
                return 'int'
            if e['name'] == 'printf':
                if not e['args'] or e['args'][0]['k'] != 'str':
                    E(e['at'], 'printf requiere una cadena de formato como primer argumento')
                else:
                    n = len(re.findall(r'%[dc]', e['args'][0]['v']))
                    if n != len(e['args']) - 1:
                        E(e['args'][0]['at'], f"el formato pide {n} valor(es) y se pasaron {len(e['args']) - 1}")
                for a in e['args'][1:]:
                    need(a)
            else:
                if len(e['args']) != f['n']:
                    E(e['at'], f"'{e['name']}' espera {f['n']} argumento(s) y recibió {len(e['args'])}")
                for a in e['args']:
                    need(a)
            e['ty'] = f['type']
            return f['type']

        def stmt(s):
            nonlocal hasRet
            k = s['k']
            if k == 'block':
                sc.append({})
                for x in s['body']:
                    stmt(x)
                sc.pop()
            elif k == 'seq':
                for x in s['body']:
                    stmt(x)
            elif k == 'decl':
                if s['init']:
                    need(s['init'])
                declare(s, 'local', bool(s['init']))
            elif k == 'expr':
                ex(s['e'])
            elif k == 'if':
                need(s['c'])
                stmt(s['th'])
                if s['el']:
                    stmt(s['el'])
            elif k == 'while':
                need(s['c'])
                stmt(s['b'])
            elif k == 'for':
                sc.append({})
                if s['i']:
                    stmt(s['i']) if s['i']['k'] == 'seq' else ex(s['i'])
                if s['c']:
                    need(s['c'])
                if s['s']:
                    ex(s['s'])
                stmt(s['b'])
                sc.pop()
            elif k == 'ret':
                hasRet = True
                if cf['type'] == 'void':
                    if s['e']:
                        E(s['at'], 'una función void no puede devolver un valor')
                elif not s['e']:
                    E(s['at'], 'se esperaba un valor en return')
                if s['e']:
                    need(s['e'])

        def cv(x):
            if x['k'] == 'num':
                return x['v']
            if x['k'] == 'un' and x['op'] == '-' and x['e']['k'] == 'num':
                return -x['e']['v']
            return None

        for d in P:
            if d['k'] == 'func':
                if d['name'] in fn:
                    E(d['at'], f"función '{d['name']}' ya definida")
                else:
                    fn[d['name']] = {'type': d['type'], 'n': len(d['params'])}
            else:
                v = cv(d['init']) if d['init'] else 0
                if v is None:
                    E(d['init']['at'], 'el inicializador global debe ser una constante')
                declare(d, 'global', True)['val'] = v or 0
        for d in P:
            if d['k'] != 'func':
                continue
            cf, used, hasRet, sc = d, set(gn), False, [G, {}]
            for p in d['params']:
                declare(p, 'param', True)
            for x in d['body']['body']:
                stmt(x)
            if d['type'] != 'void' and not hasRet:
                W(d['at'], f"la función '{d['name']}' no tiene return")
        if 'main' not in fn:
            E(Tok('x', '', 1, 1, 1), "no se encontró la función 'main'")
        return sy

    # ---------------------------------------------- código intermedio (TAC)
    def gen(self, P, opt):
        O, strs = [], []
        tc = lc = 0
        e = O.append

        def T():
            nonlocal tc
            tc += 1
            return f'_t{tc}'

        def L():
            nonlocal lc
            lc += 1
            return f'L{lc}'

        def ar(o, a, b):
            a, b = int(a), int(b)
            return {'+': lambda: wrap(a + b), '-': lambda: wrap(a - b), '*': lambda: wrap(a * b),
                    '/': lambda: wrap(cdiv(a, b)), '%': lambda: wrap(cmod(a, b)), '<': lambda: int(a < b),
                    '>': lambda: int(a > b), '<=': lambda: int(a <= b), '>=': lambda: int(a >= b),
                    '==': lambda: int(a == b), '!=': lambda: int(a != b)}[o]()

        def binop(o, a, b):
            if opt:
                if esnum(a) and esnum(b) and not (o in ('/', '%') and int(b) == 0):
                    return str(ar(o, a, b))
                if o in ('+', '-') and b == '0' or o in ('*', '/') and b == '1':
                    return a
                if o == '+' and a == '0' or o == '*' and a == '1':
                    return b
            d = T()
            e({'k': 'bin', 'd': d, 'a': a, 'o': o, 'b': b})
            return d

        def setv(t, v):
            l = O[-1] if O else None
            if v == t:
                return
            if opt and l and l.get('d') == v and v[0] == '_' and l['k'] in ('bin', 'un', 'call'):
                l['d'] = t
            else:
                e({'k': 'mov', 'd': t, 'a': v})

        def ex(x):
            k = x['k']
            if k == 'num':
                return str(x['v'])
            if k == 'var':
                return x['sym']['uid']
            if k == 'un':
                a = ex(x['e'])
                if opt and esnum(a):
                    return str(wrap(-int(a)) if x['op'] == '-' else int(not int(a)))
                d = T()
                e({'k': 'un', 'd': d, 'o': x['op'], 'a': a})
                return d
            if k == 'bin':
                if x['op'] in ('&&', '||'):
                    and_ = x['op'] == '&&'
                    d, lf, le = T(), L(), L()
                    j = 'iff' if and_ else 'ift'
                    e({'k': j, 'c': ex(x['l']), 'n': lf})
                    e({'k': j, 'c': ex(x['r']), 'n': lf})
                    e({'k': 'mov', 'd': d, 'a': '1' if and_ else '0'})
                    e({'k': 'goto', 'n': le})
                    e({'k': 'label', 'n': lf})
                    e({'k': 'mov', 'd': d, 'a': '0' if and_ else '1'})
                    e({'k': 'label', 'n': le})
                    return d
                return binop(x['op'], ex(x['l']), ex(x['r']))
            if k == 'asg':
                t = x['t']['sym']['uid']
                v = ex(x['e'])
                if x['op'] != '=':
                    v = binop(x['op'][0], t, v)
                setv(t, v)
                return t
            if x['name'] == 'printf':
                f = x['args'][0]['v']
                if f not in strs:
                    strs.append(f)
                s = strs.index(f)
                a = [ex(y) for y in x['args'][1:]]
                for v in a:
                    e({'k': 'param', 'a': v})
                e({'k': 'printf', 's': s, 'n': len(a)})
                return '0'
            a = [ex(y) for y in x['args']]
            for v in a:
                e({'k': 'param', 'a': v})
            d = T()
            e({'k': 'call', 'd': d, 'f': x['name'], 'n': len(a)})
            return d

        def stmt(s):
            k = s['k']
            if k in ('block', 'seq'):
                for x in s['body']:
                    stmt(x)
            elif k == 'decl':
                if s['init']:
                    setv(s['sym']['uid'], ex(s['init']))
            elif k == 'expr':
                ex(s['e'])
            elif k == 'if':
                c = ex(s['c'])
                le = L()
                e({'k': 'iff', 'c': c, 'n': le})
                stmt(s['th'])
                if s['el']:
                    lx = L()
                    e({'k': 'goto', 'n': lx})
                    e({'k': 'label', 'n': le})
                    stmt(s['el'])
                    e({'k': 'label', 'n': lx})
                else:
                    e({'k': 'label', 'n': le})
            elif k == 'while':
                a, b = L(), L()
                e({'k': 'label', 'n': a})
                e({'k': 'iff', 'c': ex(s['c']), 'n': b})
                stmt(s['b'])
                e({'k': 'goto', 'n': a})
                e({'k': 'label', 'n': b})
            elif k == 'for':
                a, b = L(), L()
                if s['i']:
                    stmt(s['i']) if s['i']['k'] == 'seq' else ex(s['i'])
                e({'k': 'label', 'n': a})
                if s['c']:
                    e({'k': 'iff', 'c': ex(s['c']), 'n': b})
                stmt(s['b'])
                if s['s']:
                    ex(s['s'])
                e({'k': 'goto', 'n': a})
                e({'k': 'label', 'n': b})
            elif k == 'ret':
                e({'k': 'ret', 'a': ex(s['e']) if s['e'] else '0'})

        for d in P:
            if d['k'] == 'func':
                tc = 0
                e({'k': 'func', 'name': d['name'], 'params': [p['sym']['uid'] for p in d['params']]})
                for x in d['body']['body']:
                    stmt(x)
                e({'k': 'ret', 'a': '0'})
        return {'O': O, 'strs': strs,
                'globals': [{'uid': d['sym']['uid'], 'val': d['sym']['val']} for d in P if d['k'] == 'gvar']}

    def tac(self, g):
        S = g['strs']

        def f(i):
            k = i['k']
            if k == 'func':
                return f"\nfunc {i['name']}({', '.join(i['params'])}):"
            if k == 'label':
                return i['n'] + ':'
            if k == 'goto':
                return '  goto ' + i['n']
            if k == 'iff':
                return f"  ifFalse {i['c']} goto {i['n']}"
            if k == 'ift':
                return f"  if {i['c']} goto {i['n']}"
            if k == 'bin':
                return f"  {i['d']} = {i['a']} {i['o']} {i['b']}"
            if k == 'un':
                return f"  {i['d']} = {i['o']}{i['a']}"
            if k == 'mov':
                return f"  {i['d']} = {i['a']}"
            if k == 'param':
                return '  param ' + i['a']
            if k == 'call':
                return f"  {i['d']} = call {i['f']}, {i['n']}"
            if k == 'printf':
                return f"  printf {json.dumps(S[i['s']], ensure_ascii=False)}, {i['n']}"
            return '  return ' + i['a']

        return '\n'.join([f"global {x['uid']} = {x['val']}" for x in g['globals']] + [f(i) for i in g['O']])

    # ---------------------------------------- ensamblador y código máquina
    def asm(self, g):
        O, strs, glob = g['O'], g['strs'], g['globals']
        gi = {x['uid']: i for i, x in enumerate(glob)}
        A, fs = [], {}

        def ii(op, *a):
            A.append({'op': op, 'a': list(a)})

        def pu(a):
            if esnum(a):
                ii('PUSH', int(a))
            elif a in gi:
                ii('GLOAD', gi[a])
            else:
                ii('LOAD', fs[a])

        def sto(d):
            ii('GSTORE', gi[d]) if d in gi else ii('STORE', fs[d])

        for x in glob:
            ii('PUSH', x['val'])
            ii('GSTORE', gi[x['uid']])
        ii('CALL', 'main', 0)
        ii('HALT')
        for i, x in enumerate(O):
            k = x['k']
            if k == 'func':
                sl = {p: n for n, p in enumerate(x['params'])}
                j = i + 1
                while j < len(O) and O[j]['k'] != 'func':
                    for f in ('d', 'a', 'b', 'c'):
                        v = O[j].get(f)
                        if v is not None and not esnum(v) and v not in gi and v not in sl:
                            sl[v] = len(sl)
                    j += 1
                fs = sl
                A.append({'lbl': x['name']})
                ii('ENTER', len(sl))
            elif k == 'label':
                A.append({'lbl': x['n']})
            elif k == 'goto':
                ii('JMP', x['n'])
            elif k == 'iff':
                pu(x['c'])
                ii('JZ', x['n'])
            elif k == 'ift':
                pu(x['c'])
                ii('NOT')
                ii('JZ', x['n'])
            elif k == 'bin':
                pu(x['a'])
                pu(x['b'])
                ii(BO[x['o']])
                sto(x['d'])
            elif k == 'un':
                pu(x['a'])
                ii('NEG' if x['o'] == '-' else 'NOT')
                sto(x['d'])
            elif k == 'mov':
                pu(x['a'])
                sto(x['d'])
            elif k == 'param':
                pu(x['a'])
            elif k == 'call':
                ii('CALL', x['f'], x['n'])
                sto(x['d'])
            elif k == 'printf':
                ii('PRINTF', x['s'], x['n'])
            elif k == 'ret':
                pu(x['a'])
                ii('RET')
        ad, lb = 0, {}
        for x in A:
            if 'lbl' in x:
                lb[x['lbl']] = ad
            else:
                x['ad'] = ad
                ad += SZ.get(x['op'], 1)
        B, tx = [], []
        hx = lambda n, w: format(n, 'X').zfill(w)
        for x in A:
            if 'lbl' in x:
                tx.append(x['lbl'] + ':')
                continue
            a = [lb[v] if isinstance(v, str) else v for v in x['a']]
            op = x['op']
            B.append(OPC.index(op))
            if op == 'PUSH':
                B.extend((a[0] >> (8 * k)) & 255 for k in range(4))
            elif op in ('JMP', 'JZ'):
                B.extend((a[0] & 255, (a[0] >> 8) & 255))
            elif op == 'CALL':
                B.extend((a[0] & 255, (a[0] >> 8) & 255, a[1]))
            else:
                B.extend(a)
            tx.append('  ' + hx(x['ad'], 4) + '  ' + op.ljust(7) + ', '.join(str(v) for v in x['a']))
        rows = []
        for i in range(0, len(B), 16):
            r = B[i:i + 16]
            rows.append(hx(i, 4) + ': ' + ' '.join(hx(b, 2) for b in r).ljust(47) + '  |' +
                        ''.join(chr(b) if 31 < b < 127 else '.' for b in r) + '|')
        txt = '\n'.join(tx)
        if strs:
            txt += '\n\n' + '\n'.join(f'.str {i}, {json.dumps(s, ensure_ascii=False)}' for i, s in enumerate(strs))
        return {'text': txt, 'hex': f'; {len(B)} bytes\n' + '\n'.join(rows), 'B': B, 'strs': strs, 'ng': len(glob)}

    # --------------------------------------------------- máquina virtual
    def exec(self, a):
        b, st, fr, gl = a['B'], [], [], [0] * a['ng']
        pc, loc, out, n = 0, [], [], 0

        def u8():
            nonlocal pc
            v = b[pc]
            pc += 1
            return v

        def u16():
            nonlocal pc
            v = b[pc] | b[pc + 1] << 8
            pc += 2
            return v

        def i32():
            nonlocal pc
            v = b[pc] | b[pc + 1] << 8 | b[pc + 2] << 16 | b[pc + 3] << 24
            pc += 4
            return wrap(v)

        try:
            while True:
                n += 1
                if n > 2_000_000:
                    raise RuntimeError('límite de pasos excedido (¿bucle infinito?)')
                o = OPC[b[pc]]
                pc += 1
                if o == 'HALT':
                    break
                elif o == 'PUSH':
                    st.append(i32())
                elif o == 'LOAD':
                    st.append(loc[u8()])
                elif o == 'STORE':
                    loc[u8()] = st.pop()
                elif o == 'GLOAD':
                    st.append(gl[u8()])
                elif o == 'GSTORE':
                    gl[u8()] = st.pop()
                elif o == 'NOT':
                    st.append(int(not st.pop()))
                elif o == 'NEG':
                    st.append(wrap(-st.pop()))
                elif o == 'JMP':
                    pc = u16()
                elif o == 'JZ':
                    t = u16()
                    if not st.pop():
                        pc = t
                elif o == 'CALL':
                    t, k = u16(), u8()
                    args = st[len(st) - k:]
                    del st[len(st) - k:]
                    fr.append((pc, loc))
                    loc, pc = args, t
                elif o == 'RET':
                    v = st.pop()
                    pc, loc = fr.pop()
                    st.append(v)
                elif o == 'PRINTF':
                    i, k = u8(), u8()
                    args = st[len(st) - k:]
                    del st[len(st) - k:]
                    it = iter(args)
                    out.append(re.sub(r'%([dc%])', lambda m: '%' if m.group(1) == '%' else (
                        str(next(it)) if m.group(1) == 'd' else chr(next(it))), a['strs'][i]))
                elif o == 'ENTER':
                    k = u8()
                    loc.extend([0] * (k - len(loc)))
                else:
                    y = st.pop()
                    x = st.pop()
                    st.append(VMOPS[o](x, y))
            return {'text': ''.join(out) + f"\n[proceso terminado con código {st.pop() if st else 0}]", 'err': False}
        except Exception as ex:
            return {'text': ''.join(out) + f'\n[error en ejecución: {ex}]', 'err': True}

    # -------------------------------------------------------- orquestación
    def compile(self, src):
        self.D = []
        F, rerr = {}, False
        T = self.lex(src)
        nombres = {'kw': 'RESERVADA', 'id': 'ID', 'num': 'NUMERO', 'str': 'CADENA', 'op': 'OPERADOR'}
        F['tokens.lex'] = '\n'.join(
            f'{t.l}:{t.c}'.ljust(8) + nombres[t.t].ljust(11) + (json.dumps(t.v, ensure_ascii=False) if t.t == 'str' else str(t.v))
            for t in T if t.t != 'eof')
        ne = lambda: any(d['sev'] == 'e' for d in self.D)
        P = Parser(T, self.diag).top()
        if not ne():
            sy = self.sem(P)
            F['ast.json'] = json.dumps(limpiar(P), indent=1, ensure_ascii=False)
            F['simbolos.sym'] = '\n'.join(['ÁMBITO     NOMBRE      TIPO    CLASE    LÍN'] + [
                ''.join(str(v).ljust(w) for v, w in zip(r, (11, 12, 8, 9, 4))) for r in sy])
            if not ne():
                g0, g1 = self.gen(P, False), self.gen(P, True)
                F['programa.tac'] = self.tac(g0)
                F['programa.opt.tac'] = self.tac(g1)
                a = self.asm(g1)
                F['programa.asm'] = a['text']
                F['programa.bin'] = a['hex']
                r = self.exec(a)
                F['salida.txt'] = r['text']
                rerr = r['err']
        nerr = sum(1 for d in self.D if d['sev'] == 'e')
        nw = len(self.D) - nerr
        F['errores.log'] = '\n'.join(
            f"[{d['ph']}] {'ERROR' if d['sev'] == 'e' else 'AVISO'} línea {d['l']}:{d['c']}  {d['msg']}"
            for d in self.D) + ('\n\n' if self.D else '') + f'{nerr} error(es), {nw} aviso(s)'
        return {'F': {n: F[n] for n, _, _ in ARCHIVOS if n in F}, 'ne': nerr, 'nw': nw, 'rerr': rerr, 'D': list(self.D)}


# ======================================================================
#  EJEMPLOS
# ======================================================================
EJEMPLOS = [
    ('Fibonacci (compila y se ejecuta)', r'''#include <stdio.h>

int fib(int n) {
  if (n < 2) return n;
  return fib(n - 1) + fib(n - 2);
}

int main() {
  int i;
  int total = 0;
  for (i = 0; i < 10; i++) {
    printf("fib(%d) = %d\n", i, fib(i));
    total += fib(i);
  }
  printf("suma = %d\n", total * 2 + 3 * 4);
  return 0;
}
'''),
    ('Errores semánticos', r'''int suma(int a, int b) { return a + b; }
void hola() { printf("hola\n"); }
int main() {
  int x = 5;
  int y;
  z = x + 1;
  int x = 2;
  printf("%d\n", suma(x));
  int r = hola();
  return y / 0;
}
'''),
    ('Errores léxicos y sintácticos', r'''int main() {
  int a = 3
  int b = a * 2 @;
  while (a < 10 {
    a++;
  }
  return b;
}
'''),
    ('Variables globales, while y &&', r'''int limite = 5;

int main() {
  int i = 0;
  int pares = 0;
  while (i < limite * 2 && i >= 0) {
    if (i % 2 == 0) pares += 1;
    i++;
  }
  printf("pares: %d de %d\n", pares, i);
  return pares;
}
'''),
]

# ======================================================================
#  RESALTADO DE SINTAXIS
# ======================================================================
C_RX = re.compile(r'(?P<c>//.*|/\*[\s\S]*?\*/)|(?P<s>"(?:\\.|[^"\\\n])*"?)|(?P<p>^[ \t]*#.*)|'
                  r'(?P<k>\b(?:int|void|char|if|else|while|for|return)\b)|(?P<n>\b\d+\b)|'
                  r'(?P<f>\b[A-Za-z_]\w*(?=\s*\())', re.M)
TAC_RX = re.compile(r'(?P<c>;.*|^[ \t]*[0-9A-F]{4}(?=  ))|(?P<s>"(?:[^"\\]|\\.)*")|'
                    r'(?P<l>^[ \t]*[\w.$]+:|^func\b.*)|'
                    r'(?P<k>\b(?:ifFalse|if|goto|param|call|return|printf|global|PUSH|LOAD|STORE|GLOAD|GSTORE|ADD|SUB|MUL|'
                    r'DIV|MOD|LT|GT|LE|GE|EQ|NE|NOT|NEG|JMP|JZ|CALL|RET|PRINTF|ENTER|HALT)\b)|'
                    r'(?P<n>-?\b\d+\b)|(?P<t>\b_t\d+)', re.M)
JSON_RX = re.compile(r'(?P<f>"(?:\\.|[^"\\])*"(?=\s*:))|(?P<s>"(?:\\.|[^"\\])*")|(?P<n>-?\b\d+\b)|'
                     r'(?P<k>\b(?:true|false|null)\b)')
HEX_RX = re.compile(r'(?P<c>^;.*)|(?P<l>^[0-9A-F]{4}:)|(?P<s>\|.*\|$)', re.M)
LENG = {'c': C_RX, 'tac': TAC_RX, 'json': JSON_RX, 'hex': HEX_RX}
COLORES = {'k': '#b42a8a', 's': '#0f7b4d', 'n': '#b45309', 'c': '#8a8f98', 'f': '#1d5fd1', 'l': '#7c3aed',
           't': '#0e7490', 'p': '#7c3aed'}


def resaltar(w, texto, rx):
    starts = [0] + [m.end() for m in re.finditer('\n', texto)]

    def ix(o):
        l = bisect_right(starts, o)
        return f'{l}.{o - starts[l - 1]}'

    for m in rx.finditer(texto):
        if m.lastgroup and m.end() > m.start():
            w.tag_add(m.lastgroup, ix(m.start()), ix(m.end()))


# ======================================================================
#  INTERFAZ GRÁFICA (tkinter)
# ======================================================================
class App:
    def __init__(self, root, archivo=None):
        self.root = root
        root.title('Mini compilador de C')
        root.geometry('1320x800')
        self.cc, self.R, self.cur, self.aid, self.ruta = Compilador(), None, 'programa.tac', None, None
        self.fx = tkfont.nametofont('TkFixedFont').copy()
        self.fx.configure(size=11)

        tb = ttk.Frame(root, padding=6)
        tb.pack(fill='x')
        ttk.Button(tb, text='Abrir .c…', command=self.abrir).pack(side='left')
        ttk.Button(tb, text='Guardar .c…', command=self.guardar).pack(side='left', padx=4)
        self.cb = ttk.Combobox(tb, state='readonly', width=36, values=[n for n, _ in EJEMPLOS])
        self.cb.set('Cargar ejemplo…')
        self.cb.pack(side='left', padx=8)
        self.cb.bind('<<ComboboxSelected>>', self.ejemplo)
        ttk.Button(tb, text='▶ Compilar y ejecutar (F5)', command=self.compilar).pack(side='left')
        ttk.Button(tb, text='Exportar archivos…', command=self.exportar).pack(side='left', padx=4)
        self.st = tk.Label(tb, text='', font=('TkDefaultFont', 10, 'bold'))
        self.st.pack(side='right', padx=6)

        pw = ttk.PanedWindow(root, orient='horizontal')
        pw.pack(fill='both', expand=True, padx=6, pady=(0, 6))
        izq = ttk.PanedWindow(pw, orient='vertical')
        pw.add(izq, weight=1)

        # ---- editor
        ef = ttk.LabelFrame(izq, text='Código fuente (C)')
        izq.add(ef, weight=3)
        self.gut = tk.Text(ef, width=4, padx=4, takefocus=0, border=0, background='#f0f0ee', foreground='#888',
                           state='disabled', font=self.fx, wrap='none', cursor='arrow')
        self.ed = tk.Text(ef, undo=True, wrap='none', font=self.fx, padx=6, background='#ffffff', foreground='#1f2328',
                          insertbackground='#1f2328')
        self.vsb = ttk.Scrollbar(ef, orient='vertical', command=self._yview)
        hsb = ttk.Scrollbar(ef, orient='horizontal', command=self.ed.xview)
        self.ed.configure(yscrollcommand=self._yset, xscrollcommand=hsb.set)
        hsb.pack(side='bottom', fill='x')
        self.vsb.pack(side='right', fill='y')
        self.gut.pack(side='left', fill='y')
        self.ed.pack(side='left', fill='both', expand=True)
        for t, c in COLORES.items():
            self.ed.tag_configure(t, foreground=c)
        self.ed.tag_configure('err', foreground='#d92d20', background='#fde2e0', underline=True)
        self.ed.tag_configure('warn', background='#fff1c2', underline=True)
        self.ed.tag_raise('err')
        self.ed.tag_raise('sel')
        self.ed.bind('<KeyRelease>', self.programar)
        self.ed.bind('<Tab>', lambda e: (self.ed.insert('insert', '  '), 'break')[1])

        # ---- diagnósticos
        df = ttk.LabelFrame(izq, text='Errores y avisos (clic para ir a la posición)')
        izq.add(df, weight=1)
        self.tv = ttk.Treeview(df, columns=('fase', 'tipo', 'pos', 'msg'), show='headings', height=6)
        for c, t, w in (('fase', 'Fase', 90), ('tipo', 'Tipo', 70), ('pos', 'Lín:Col', 70), ('msg', 'Mensaje', 520)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, stretch=(c == 'msg'))
        self.tv.tag_configure('e', foreground='#d92d20')
        self.tv.tag_configure('w', foreground='#b45309')
        self.tv.pack(fill='both', expand=True)
        self.tv.bind('<<TreeviewSelect>>', self.ir_a_error)

        # ---- archivos generados
        self.der = ttk.LabelFrame(pw, text='Archivos generados')
        pw.add(self.der, weight=1)
        self.lb = tk.Listbox(self.der, width=21, exportselection=False, font=self.fx, activestyle='none')
        self.lb.pack(side='left', fill='y')
        self.lb.bind('<<ListboxSelect>>', self.elegir)
        vf = ttk.Frame(self.der)
        vf.pack(side='left', fill='both', expand=True)
        self.vw = tk.Text(vf, wrap='none', font=self.fx, padx=6, state='disabled', background='#ffffff',
                          foreground='#1f2328')
        vs = ttk.Scrollbar(vf, orient='vertical', command=self.vw.yview)
        hs = ttk.Scrollbar(vf, orient='horizontal', command=self.vw.xview)
        self.vw.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        hs.pack(side='bottom', fill='x')
        vs.pack(side='right', fill='y')
        self.vw.pack(side='left', fill='both', expand=True)
        for t, c in COLORES.items():
            self.vw.tag_configure(t, foreground=c)

        root.bind('<F5>', lambda e: self.compilar())
        root.bind('<Control-s>', lambda e: self.guardar())
        root.bind('<Control-o>', lambda e: self.abrir())
        self.erroresEd = []
        if archivo:
            self._cargar(archivo)
        else:
            self.ed.insert('1.0', EJEMPLOS[0][1])
        self.compilar()

    # -- scroll sincronizado editor / numeración de líneas
    def _yset(self, a, b):
        self.vsb.set(a, b)
        self.gut.yview_moveto(a)

    def _yview(self, *a):
        self.ed.yview(*a)
        self.gut.yview(*a)

    def programar(self, ev=None):
        if ev is not None and ev.keysym in ('Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R',
                                            'Left', 'Right', 'Up', 'Down', 'Home', 'End', 'F5'):
            return
        if self.aid:
            self.root.after_cancel(self.aid)
        self.aid = self.root.after(500, self.compilar)

    # -- acciones
    def _cargar(self, ruta):
        with open(ruta, encoding='utf-8', errors='replace') as f:
            txt = f.read()
        self.ed.delete('1.0', 'end')
        self.ed.insert('1.0', txt)
        self.ruta = ruta
        self.root.title(f'Mini compilador de C — {os.path.basename(ruta)}')

    def abrir(self):
        r = filedialog.askopenfilename(filetypes=[('Código C', '*.c *.h'), ('Todos', '*.*')])
        if r:
            self._cargar(r)
            self.compilar()

    def guardar(self):
        r = self.ruta or filedialog.asksaveasfilename(defaultextension='.c', filetypes=[('Código C', '*.c')])
        if r:
            with open(r, 'w', encoding='utf-8', newline='\n') as f:
                f.write(self.ed.get('1.0', 'end-1c'))
            self.ruta = r
            self.root.title(f'Mini compilador de C — {os.path.basename(r)}')

    def ejemplo(self, ev=None):
        self.ed.delete('1.0', 'end')
        self.ed.insert('1.0', EJEMPLOS[self.cb.current()][1])
        self.ruta = None
        self.compilar()

    def exportar(self):
        if not self.R:
            self.compilar()
        d = filedialog.askdirectory(title='Carpeta donde guardar los archivos generados')
        if not d:
            return
        for n, txt in self.R['F'].items():
            with open(os.path.join(d, n), 'w', encoding='utf-8', newline='\n') as f:
                f.write(txt)
        messagebox.showinfo('Exportar', f"Se guardaron {len(self.R['F'])} archivos en:\n{d}")

    def compilar(self):
        self.aid = None
        src = self.ed.get('1.0', 'end-1c')
        try:
            self.R = self.cc.compile(src)
        except Exception as ex:   # error interno inesperado
            messagebox.showerror('Error interno del compilador', repr(ex))
            return
        self.pintar_editor(src)
        self.pintar_diag()
        self.lista()
        self.mostrar()

    def pintar_editor(self, src):
        for t in list(COLORES) + ['err', 'warn']:
            self.ed.tag_remove(t, '1.0', 'end')
        resaltar(self.ed, src, C_RX)
        lines = src.split('\n')
        for d in self.R['D']:
            l = min(d['l'], len(lines))
            ln = lines[l - 1]
            if not ln:
                continue
            col = min(d['c'] - 1, len(ln) - 1)
            fin = min(col + d['len'], len(ln))
            self.ed.tag_add('err' if d['sev'] == 'e' else 'warn', f'{l}.{col}', f'{l}.{fin}')
        self.gut.configure(state='normal')
        self.gut.delete('1.0', 'end')
        self.gut.insert('1.0', '\n'.join(str(i) for i in range(1, len(lines) + 1)))
        self.gut.tag_configure('r', justify='right')
        self.gut.tag_add('r', '1.0', 'end')
        self.gut.configure(state='disabled')
        self.gut.yview_moveto(self.ed.yview()[0])

    def pintar_diag(self):
        self.tv.delete(*self.tv.get_children())
        for i, d in enumerate(self.R['D']):
            self.tv.insert('', 'end', iid=str(i), tags=(d['sev'],),
                           values=(d['ph'], 'ERROR' if d['sev'] == 'e' else 'AVISO', f"{d['l']}:{d['c']}", d['msg']))
        R = self.R
        if R['ne']:
            self.st.configure(text=f"✗ {R['ne']} error(es), {R['nw']} aviso(s)", fg='#d92d20')
        else:
            self.st.configure(text='✓ Compilado' + (f" · {R['nw']} aviso(s)" if R['nw'] else '') +
                              (' · error en ejecución' if R['rerr'] else ''), fg='#0f7b4d')

    def ir_a_error(self, ev=None):
        sel = self.tv.selection()
        if not sel:
            return
        d = self.R['D'][int(sel[0])]
        a = f"{d['l']}.{max(d['c'] - 1, 0)}"
        b = f"{a}+{d['len']}c"
        self.ed.focus_set()
        self.ed.tag_remove('sel', '1.0', 'end')
        self.ed.tag_add('sel', a, b)
        self.ed.mark_set('insert', a)
        self.ed.see(a)

    def lista(self):
        F = self.R['F']
        if self.cur not in F:
            self.cur = 'errores.log' if self.R['ne'] else 'programa.tac'
        self.lb.delete(0, 'end')
        for i, (n, _, _) in enumerate(ARCHIVOS):
            ok = n in F
            marca = ('✗' if n == 'errores.log' and self.R['ne'] else '✓') if ok else '–'
            self.lb.insert('end', f'{marca} {n}')
            self.lb.itemconfig(i, foreground='#222' if ok else '#aaa')
        self.lb.selection_set([n for n, _, _ in ARCHIVOS].index(self.cur))

    def elegir(self, ev=None):
        s = self.lb.curselection()
        if not s:
            return
        n = ARCHIVOS[s[0]][0]
        if n in self.R['F']:
            self.cur = n
            self.mostrar()
        else:   # archivo no generado: se conserva la selección actual
            self.lb.selection_clear(0, 'end')
            self.lb.selection_set([a for a, _, _ in ARCHIVOS].index(self.cur))

    def mostrar(self):
        n, lang, desc = next(a for a in ARCHIVOS if a[0] == self.cur)
        txt = self.R['F'][n]
        self.der.configure(text=f'{n}  —  {desc}')
        self.vw.configure(state='normal')
        self.vw.delete('1.0', 'end')
        self.vw.insert('1.0', txt)
        for t in COLORES:
            self.vw.tag_remove(t, '1.0', 'end')
        if lang in LENG:
            resaltar(self.vw, txt, LENG[lang])
        self.vw.configure(state='disabled')


# ======================================================================
#  PUNTO DE ENTRADA
# ======================================================================
def modo_consola(ruta, salida):
    with open(ruta, encoding='utf-8', errors='replace') as f:
        src = f.read()
    R = Compilador().compile(src)
    for d in R['D']:
        print(f"{ruta}:{d['l']}:{d['c']}: {'error' if d['sev'] == 'e' else 'aviso'} [{d['ph']}] {d['msg']}")
    os.makedirs(salida, exist_ok=True)
    for n, txt in R['F'].items():
        with open(os.path.join(salida, n), 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
    print(f"{R['ne']} error(es), {R['nw']} aviso(s). {len(R['F'])} archivos generados en '{salida}'.")
    if 'salida.txt' in R['F']:
        print('--- salida del programa ---')
        print(R['F']['salida.txt'])
    return 1 if R['ne'] else 0


def main():
    ap = argparse.ArgumentParser(description='Mini compilador de C con interfaz tkinter')
    ap.add_argument('archivo', nargs='?', help='archivo .c a cargar')
    ap.add_argument('-o', '--salida', help='carpeta de salida (activa el modo consola, sin GUI)')
    ap.add_argument('--cli', action='store_true', help='modo consola (usa carpeta "salida" si no se indica -o)')
    a = ap.parse_args()
    if a.cli or a.salida:
        if not a.archivo:
            ap.error('el modo consola necesita un archivo .c')
        sys.exit(modo_consola(a.archivo, a.salida or 'salida'))
    if tk is None:
        sys.exit('tkinter no está instalado. En Linux: sudo apt install python3-tk  (o usa el modo consola con -o)')
    root = tk.Tk()
    App(root, a.archivo)
    root.mainloop()


if __name__ == '__main__':
    main()
