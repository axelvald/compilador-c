"""Interfaz gráfica (tkinter): editor, entrada/salida del programa, problemas y una
pestaña por cada fase del compilador.

El programa se ejecuta por tandas, intercaladas con los eventos de la ventana,
para que la interfaz nunca se congele aunque el programa tenga un bucle infinito.
"""
from __future__ import annotations

import glob
import os
import re
import sys
import time
import tkinter as tk
from bisect import bisect_right
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont
from typing import List, Optional, Tuple

from . import gatitos
from .comun import NOMBRE_APP, PALABRAS_RESERVADAS
from .ensamblador import OPCODES
from .pipeline import ARCHIVOS, Resultado, completar, preparar

CARPETA_EJEMPLOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ejemplos')
PROGRAMA_NUEVO = '#include <stdio.h>\n\nint main() {\n  printf("hola\\n");\n  return 0;\n}\n'
ESPERA_RECOMPILAR_MS = 600
PASOS_POR_TANDA = 40_000        # instrucciones de la VM entre respiro y respiro de la ventana (~15 ms)
TAMANOS_LETRA = (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28)

# ------------------------------------------------------------------ colores
COLOR_ERROR = '#c62828'
COLOR_AVISO = '#a15c00'
COLOR_OK = '#1b7f3b'
COLOR_TENUE = '#6b7280'
COLORES = {'k': '#a626a4', 's': '#3a8a2e', 'n': '#b45309', 'c': '#8a8f98', 'f': '#2a5bd7', 'l': '#7c3aed',
           't': '#0e7490', 'p': '#7c3aed'}
CONSOLA_FONDO, CONSOLA_TEXTO = '#1e1f22', '#e6e6e6'

# ------------------------------------------------------------- resaltado
_PALABRAS = '|'.join(PALABRAS_RESERVADAS)
_INSTRUCCIONES_TAC = 'ifFalse|if|goto|param|call|return|printf|scanf|alloc|global'

RX_C = re.compile(r'(?P<c>//.*|/\*[\s\S]*?\*/)|(?P<s>"(?:\\.|[^"\\\n])*"?|\'(?:\\.|[^\'\\\n])\')|'
                  r'(?P<p>^[ \t]*#.*)|'
                  rf'(?P<k>\b(?:{_PALABRAS})\b)|(?P<n>\b\d+\b)|'
                  r'(?P<f>\b[A-Za-z_]\w*(?=\s*\())', re.M)
RX_TAC = re.compile(r'(?P<c>;.*|^[ \t]*[0-9A-F]{4}(?=  ))|(?P<s>"(?:[^"\\]|\\.)*")|'
                    r'(?P<l>^[ \t]*[\w.$]+:|^func\b.*)|'
                    rf'(?P<k>\b(?:{_INSTRUCCIONES_TAC}|{"|".join(OPCODES)})\b|\(char\))|'
                    r'(?P<n>-?\b\d+\b)|(?P<t>\$t\d+)', re.M)
RX_JSON = re.compile(r'(?P<f>"(?:\\.|[^"\\])*"(?=\s*:))|(?P<s>"(?:\\.|[^"\\])*")|(?P<n>-?\b\d+\b)|'
                     r'(?P<k>\b(?:true|false|null)\b)')
RX_HEX = re.compile(r'(?P<c>^;.*)|(?P<l>^[0-9A-F]{4}:)|(?P<s>\|.*\|$)', re.M)
RESALTADO = {'c': RX_C, 'tac': RX_TAC, 'json': RX_JSON, 'hex': RX_HEX}

# Pestañas de las fases: (archivo, título). La de ejecución va aparte.
PESTANAS = (('tokens.lex', '1 · Tokens'), ('ast.json', '2 · Árbol'), ('simbolos.sym', '3 · Símbolos'),
            ('programa.tac', '4 · Intermedio'), ('programa.opt.tac', '5 · Optimizado'),
            ('programa.asm', '6 · Ensamblador'), ('programa.bin', '7 · Binario'), ('errores.log', 'Registro'))
EXPLICACION = {
    'tokens.lex': 'El análisis léxico parte el texto en tokens: palabras reservadas, nombres, números y '
                  'operadores. Cada uno con su línea:columna.',
    'ast.json': 'El análisis sintáctico organiza los tokens en un árbol que representa la estructura del '
                'programa (sin paréntesis ni punto y coma).',
    'simbolos.sym': 'El análisis semántico registra cada variable con su ámbito, tipo y clase, y comprueba que '
                    'todo tenga sentido.',
    'programa.tac': 'Código de tres direcciones: cada instrucción hace una sola operación. Los temporales son '
                    '$t1, $t2... y las etiquetas .L1, .L2...',
    'programa.opt.tac': 'El mismo código optimizado: constantes precalculadas (2*3 → 6), operaciones inútiles '
                        'eliminadas (x+0 → x) y copias de más quitadas.',
    'programa.asm': 'Instrucciones para la máquina de pila: cada una toma sus operandos de la pila y deja ahí '
                    'el resultado. La columna izquierda es la dirección.',
    'programa.bin': 'El código máquina final, byte por byte, en hexadecimal. Esto es lo que ejecuta la máquina '
                    'virtual.',
    'errores.log': 'Todos los diagnósticos de todas las fases, como texto.',
}
LENGUAJE = {a.nombre: a.lenguaje for a in ARCHIVOS}


def resaltar(widget: tk.Text, texto: str, rx) -> None:
    inicios = [0] + [m.end() for m in re.finditer('\n', texto)]

    def indice(offset: int) -> str:
        linea = bisect_right(inicios, offset)
        return f'{linea}.{offset - inicios[linea - 1]}'

    for m in rx.finditer(texto):
        if m.lastgroup and m.end() > m.start():
            widget.tag_add(m.lastgroup, indice(m.start()), indice(m.end()))


def leer(ruta: str) -> str:
    with open(ruta, encoding='utf-8', errors='replace') as f:
        return f.read()


def cargar_ejemplos() -> List[Tuple[str, str, str]]:
    """(nombre, código, entrada) de cada programa de la carpeta ejemplos/.
    La entrada sale del archivo .entrada del mismo nombre, si existe."""
    ejemplos = []
    for ruta in sorted(glob.glob(os.path.join(CARPETA_EJEMPLOS, '*.c'))):
        ruta_entrada = ruta[:-2] + '.entrada'
        entrada = leer(ruta_entrada) if os.path.exists(ruta_entrada) else ''
        ejemplos.append((os.path.basename(ruta), leer(ruta), entrada))
    return ejemplos


def texto_de_solo_lectura(padre, fuente, **opciones) -> tk.Text:
    """Un Text de solo lectura con barras de desplazamiento, empaquetado en `padre`."""
    marco = ttk.Frame(padre)
    marco.pack(fill='both', expand=True)
    texto = tk.Text(marco, wrap='none', font=fuente, padx=8, pady=6, state='disabled', borderwidth=0,
                    highlightthickness=0, **opciones)
    vs = ttk.Scrollbar(marco, orient='vertical', command=texto.yview)
    hs = ttk.Scrollbar(marco, orient='horizontal', command=texto.xview)
    texto.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
    hs.pack(side='bottom', fill='x')
    vs.pack(side='right', fill='y')
    texto.pack(side='left', fill='both', expand=True)
    for tag, color in COLORES.items():
        texto.tag_configure(tag, foreground=color)
    return texto


def poner_texto(widget: tk.Text, texto: str, lenguaje: str = '') -> None:
    widget.configure(state='normal')
    widget.delete('1.0', 'end')
    widget.insert('1.0', texto)
    if lenguaje in RESALTADO:
        resaltar(widget, texto, RESALTADO[lenguaje])
    widget.configure(state='disabled')


# ===================================================================== app
class App:
    def __init__(self, root: tk.Tk, archivo: Optional[str] = None):
        self.root = root
        self.resultado: Optional[Resultado] = None
        self.ruta: Optional[str] = None
        self.modificado = False
        self.pendiente = None                   # recompilación programada (after)
        self.trabajo = 0                        # número de la última compilación pedida
        self.ejemplos = cargar_ejemplos()

        self.fuente = tkfont.nametofont('TkFixedFont').copy()
        self.fuente.configure(size=11)
        self.fuente_tenue = tkfont.nametofont('TkDefaultFont').copy()
        self.fuente_negrita = tkfont.nametofont('TkDefaultFont').copy()
        self.fuente_negrita.configure(weight='bold')

        root.title(NOMBRE_APP)
        pantalla_ancho, pantalla_alto = root.winfo_screenwidth(), root.winfo_screenheight()
        self.ancho = min(1500, int(pantalla_ancho * 0.9))
        root.geometry(f'{self.ancho}x{min(950, int(pantalla_alto * 0.85))}')
        root.minsize(900, 560)
        self._estilos()
        self._barra_herramientas()
        self._barra_estado()
        self._cuerpo()
        self._atajos()

        if archivo:
            self._cargar(archivo)
        elif self.ejemplos:
            self.combo.current(0)
            self._poner_programa(self.ejemplos[0][1], self.ejemplos[0][2])
            self.titulo_editor.configure(text=f'Código fuente — ejemplo {self.ejemplos[0][0]}')
            root.title(f'{self.ejemplos[0][0]} — {NOMBRE_APP}')
        else:
            self._poner_programa(PROGRAMA_NUEVO, '')
        root.protocol('WM_DELETE_WINDOW', self.salir)
        self.compilar()

    # ======================================================== construcción
    def _estilos(self) -> None:
        estilo = ttk.Style(self.root)
        estilo.configure('Ejecutar.TButton', font=self.fuente_negrita)
        estilo.configure('Titulo.TLabel', font=self.fuente_negrita)
        estilo.configure('Tenue.TLabel', foreground=COLOR_TENUE)

    def _barra_herramientas(self) -> None:
        barra = ttk.Frame(self.root, padding=(8, 6))
        barra.pack(side='top', fill='x')
        for texto, comando in (('Nuevo', self.nuevo), ('Abrir…', self.abrir), ('Guardar', self.guardar)):
            ttk.Button(barra, text=texto, command=comando).pack(side='left', padx=(0, 4))
        ttk.Separator(barra, orient='vertical').pack(side='left', fill='y', padx=8)
        ttk.Label(barra, text='Ejemplos:').pack(side='left', padx=(0, 4))
        self.combo = ttk.Combobox(barra, state='readonly', width=30, values=[n for n, _, _ in self.ejemplos])
        self.combo.pack(side='left')
        self.combo.bind('<<ComboboxSelected>>', self.cargar_ejemplo)
        ttk.Separator(barra, orient='vertical').pack(side='left', fill='y', padx=8)
        ttk.Button(barra, text='▶  Ejecutar  (F5)', style='Ejecutar.TButton',
                   command=self.compilar).pack(side='left')
        ttk.Button(barra, text='Exportar fases…', command=self.exportar).pack(side='left', padx=4)
        ttk.Button(barra, text='A+', width=3, command=lambda: self.zoom(+1)).pack(side='right')
        ttk.Button(barra, text='A−', width=3, command=lambda: self.zoom(-1)).pack(side='right', padx=4)
        ttk.Label(barra, text='Letra:', style='Tenue.TLabel').pack(side='right')

    def _barra_estado(self) -> None:
        barra = ttk.Frame(self.root, padding=(8, 3))
        barra.pack(side='bottom', fill='x')
        ttk.Separator(self.root, orient='horizontal').pack(side='bottom', fill='x')
        fondo = ttk.Style(self.root).lookup('TFrame', 'background') or '#f0f0f0'
        escala = self.root.winfo_fpixels('1i') / 96
        self.mascota = gatitos.Mascota(barra, fondo, escala, al_hacer_clic=self._mostrar_consejo)
        self.mascota.canvas.pack(side='left', padx=(0, 6))
        self.estado = tk.Label(barra, text='', font=self.fuente_negrita, anchor='w')
        self.estado.pack(side='left')
        self.posicion = ttk.Label(barra, text='Ln 1, Col 1', style='Tenue.TLabel')
        self.posicion.pack(side='right')
        self.pista = ttk.Label(barra, text='', style='Tenue.TLabel', anchor='w')
        self.pista.pack(side='left', fill='x', expand=True, padx=16)

    def _cuerpo(self) -> None:
        horizontal = tk.PanedWindow(self.root, orient='horizontal', sashwidth=6, borderwidth=0,
                                    sashrelief='flat')
        horizontal.pack(fill='both', expand=True, padx=8, pady=(0, 4))
        izquierda = tk.PanedWindow(horizontal, orient='vertical', sashwidth=6, borderwidth=0, sashrelief='flat')
        horizontal.add(izquierda, minsize=380, stretch='always')
        izquierda.add(self._editor(izquierda), minsize=200, stretch='always')
        izquierda.add(self._problemas(izquierda), minsize=110, height=170, stretch='never')
        horizontal.add(self._fases(horizontal), minsize=380, stretch='always')
        self.root.update_idletasks()
        horizontal.sash_place(0, int(self.ancho * 0.48), 0)

    def _editor(self, padre) -> ttk.Frame:
        marco = ttk.Frame(padre)
        self.titulo_editor = ttk.Label(marco, text='Código fuente', style='Titulo.TLabel')
        self.titulo_editor.pack(anchor='w', pady=(0, 3))
        caja = ttk.Frame(marco, borderwidth=1, relief='solid')
        caja.pack(fill='both', expand=True)
        self.numeros = tk.Text(caja, width=4, padx=6, takefocus=0, borderwidth=0, highlightthickness=0,
                               background='#f3f4f6', foreground='#9ca3af', state='disabled', font=self.fuente,
                               wrap='none', cursor='arrow')
        self.editor = tk.Text(caja, undo=True, maxundo=-1, wrap='none', font=self.fuente, padx=8, pady=0,
                              borderwidth=0, highlightthickness=0, background='#ffffff', foreground='#1f2328',
                              insertbackground='#1f2328', selectbackground='#cfe3ff',
                              inactiveselectbackground='#e5eefc')
        self.scroll_v = ttk.Scrollbar(caja, orient='vertical', command=self._yview)
        scroll_h = ttk.Scrollbar(caja, orient='horizontal', command=self.editor.xview)
        self.editor.configure(yscrollcommand=self._yset, xscrollcommand=scroll_h.set)
        scroll_h.pack(side='bottom', fill='x')
        self.scroll_v.pack(side='right', fill='y')
        self.numeros.pack(side='left', fill='y')
        self.editor.pack(side='left', fill='both', expand=True)
        self.editor.tag_configure('linea_actual', background='#f5f8ff')
        for tag, color in COLORES.items():
            self.editor.tag_configure(tag, foreground=color)
        self.editor.tag_configure('err', foreground=COLOR_ERROR, background='#fde7e7', underline=True)
        self.editor.tag_configure('warn', background='#fff3c4', underline=True)
        self.editor.tag_lower('linea_actual')
        self.editor.tag_raise('err')
        self.editor.tag_raise('sel')
        self.numeros.tag_configure('der', justify='right')
        return marco

    def _problemas(self, padre) -> ttk.Frame:
        marco = ttk.Frame(padre)
        self.titulo_problemas = ttk.Label(marco, text='Problemas', style='Titulo.TLabel')
        self.titulo_problemas.pack(anchor='w', pady=(6, 3))
        caja = ttk.Frame(marco)
        caja.pack(fill='both', expand=True)
        self.tabla = ttk.Treeview(caja, columns=('tipo', 'pos', 'fase', 'msg'), show='headings', height=4)
        for col, titulo, ancho, estira in (('tipo', 'Tipo', 80, False), ('pos', 'Línea', 70, False),
                                           ('fase', 'Fase', 100, False), ('msg', 'Mensaje', 400, True)):
            self.tabla.heading(col, text=titulo, anchor='w')
            self.tabla.column(col, width=ancho, stretch=estira, anchor='w')
        self.tabla.tag_configure('error', foreground=COLOR_ERROR)
        self.tabla.tag_configure('aviso', foreground=COLOR_AVISO)
        self.tabla.tag_configure('ok', foreground=COLOR_TENUE)
        vs = ttk.Scrollbar(caja, orient='vertical', command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=vs.set)
        vs.pack(side='right', fill='y')
        self.tabla.pack(side='left', fill='both', expand=True)
        self.tabla.bind('<<TreeviewSelect>>', self.ir_a_problema)
        return marco

    def _fases(self, padre) -> ttk.Frame:
        marco = ttk.Frame(padre)
        self.pestanas = ttk.Notebook(marco)
        self.pestanas.pack(fill='both', expand=True)

        # --- pestaña de ejecución: entrada (scanf) y salida (printf)
        ejecucion = ttk.Frame(self.pestanas, padding=(8, 8, 8, 4))
        self.pestanas.add(ejecucion, text='  ▶ Ejecución  ')
        ttk.Label(ejecucion, text='Entrada', style='Titulo.TLabel').pack(anchor='w')
        ttk.Label(ejecucion, text='Lo que leerá scanf. Escribe aquí los datos antes de ejecutar.',
                  style='Tenue.TLabel').pack(anchor='w', pady=(0, 3))
        caja = ttk.Frame(ejecucion, borderwidth=1, relief='solid')
        caja.pack(fill='x')
        self.entrada = tk.Text(caja, height=4, wrap='word', font=self.fuente, padx=8, pady=4, borderwidth=0,
                               highlightthickness=0, undo=True)
        self.entrada.pack(fill='x')
        self.entrada.bind('<<Modified>>', self._entrada_modificada)
        ttk.Label(ejecucion, text='Salida', style='Titulo.TLabel').pack(anchor='w', pady=(10, 3))
        self.salida = texto_de_solo_lectura(ejecucion, self.fuente, background=CONSOLA_FONDO,
                                            foreground=CONSOLA_TEXTO, insertbackground=CONSOLA_TEXTO)
        self.salida.tag_configure('fin_ok', foreground='#8bd49c')
        self.salida.tag_configure('fin_error', foreground='#ff8a80')
        self.salida.tag_configure('tenue', foreground='#9aa0a6')

        # --- una pestaña por fase
        self.visores = {}
        for archivo, titulo in PESTANAS:
            pagina = ttk.Frame(self.pestanas, padding=(0, 6, 0, 0))
            self.pestanas.add(pagina, text=f'  {titulo}  ')   # espacios: margen que Tk sí mide bien
            explicacion = ttk.Label(pagina, text=EXPLICACION[archivo], style='Tenue.TLabel', wraplength=560,
                                    justify='left')
            explicacion.pack(anchor='w', padx=8, pady=(0, 6))
            pagina.bind('<Configure>', lambda e, lbl=explicacion: lbl.configure(wraplength=max(200, e.width - 24)))
            self.visores[archivo] = texto_de_solo_lectura(pagina, self.fuente, background='#ffffff',
                                                          foreground='#1f2328')
        return marco

    def _atajos(self) -> None:
        r, ed = self.root, self.editor
        r.bind('<F5>', lambda e: self.compilar())
        r.bind('<Control-s>', lambda e: self.guardar())
        r.bind('<Control-o>', lambda e: self.abrir())
        r.bind('<Control-n>', lambda e: self.nuevo())
        for tecla in ('<Control-plus>', '<Control-equal>', '<Control-KP_Add>'):
            r.bind(tecla, lambda e: self.zoom(+1))
        for tecla in ('<Control-minus>', '<Control-KP_Subtract>'):
            r.bind(tecla, lambda e: self.zoom(-1))
        r.bind('<Control-MouseWheel>', lambda e: self.zoom(+1 if e.delta > 0 else -1))
        # en un Text, Ctrl+O y Ctrl+N ya hacen otra cosa (insertar línea, bajar): se anulan
        for widget in (self.editor, self.entrada):
            widget.bind('<Control-o>', lambda e: (self.abrir(), 'break')[1])
            widget.bind('<Control-n>', lambda e: (self.nuevo(), 'break')[1])
        ed.bind('<<Modified>>', self._editor_modificado)
        ed.bind('<KeyRelease>', self._cursor_movido)
        ed.bind('<ButtonRelease-1>', self._cursor_movido)
        ed.bind('<Tab>', self._tabulador)
        ed.bind('<Return>', self._nueva_linea)
        ed.bind('<braceright>', self._cerrar_llave)

    # ============================================================ edición
    def _poner_programa(self, codigo: str, entrada: str) -> None:
        self.editor.delete('1.0', 'end')
        self.editor.insert('1.0', codigo)
        self.editor.edit_reset()
        self.editor.edit_modified(False)      # cargar no cuenta como "modificado"
        self.editor.mark_set('insert', '1.0')
        self.entrada.delete('1.0', 'end')
        self.entrada.insert('1.0', entrada)
        self.entrada.edit_reset()
        self.entrada.edit_modified(False)
        self._marcar_modificado(False)
        self._resaltar_editor()

    def _editor_modificado(self, ev=None) -> None:
        if self.editor.edit_modified():
            self.editor.edit_modified(False)
            self._marcar_modificado(True)
            self._resaltar_editor()
            self.programar_compilacion()

    def _entrada_modificada(self, ev=None) -> None:
        if self.entrada.edit_modified():
            self.entrada.edit_modified(False)
            self.programar_compilacion()

    def _marcar_modificado(self, valor: bool) -> None:
        self.modificado = valor
        nombre = os.path.basename(self.ruta) if self.ruta else 'sin título'
        self.root.title(f"{'● ' if valor else ''}{nombre} — {NOMBRE_APP}")
        self.titulo_editor.configure(text=f"Código fuente — {nombre}{' (sin guardar)' if valor else ''}")

    def _tabulador(self, ev=None) -> str:
        self.editor.insert('insert', '  ')
        return 'break'

    def _nueva_linea(self, ev=None) -> str:
        """Enter conserva la sangría de la línea actual y la aumenta después de '{'."""
        linea = self.editor.get('insert linestart', 'insert')
        sangria = re.match(r'[ \t]*', linea).group()
        if linea.rstrip().endswith('{'):
            sangria += '  '
        self.editor.insert('insert', '\n' + sangria)
        self.editor.see('insert')
        return 'break'

    def _cerrar_llave(self, ev=None) -> Optional[str]:
        """Al escribir '}' en una línea con solo espacios, quita un nivel de sangría."""
        antes = self.editor.get('insert linestart', 'insert')
        if antes and not antes.strip() and len(antes) >= 2:
            self.editor.delete('insert -2c', 'insert')
        return None

    def _cursor_movido(self, ev=None) -> None:
        linea, col = map(int, self.editor.index('insert').split('.'))
        self.posicion.configure(text=f'Ln {linea}, Col {col + 1}')
        self.editor.tag_remove('linea_actual', '1.0', 'end')
        self.editor.tag_add('linea_actual', 'insert linestart', 'insert lineend +1c')
        self.pista.configure(text=self._problema_en(linea, col + 1))

    def _problema_en(self, linea: int, columna: int) -> str:
        if not self.resultado:
            return ''
        for d in self.resultado.diagnosticos:
            if d.linea == linea and d.columna <= columna <= d.columna + d.longitud:
                return f"{'✗' if d.es_error else '⚠'} {d.mensaje}"
        return ''

    def _resaltar_editor(self) -> None:
        fuente = self.editor.get('1.0', 'end-1c')
        for tag in COLORES:
            self.editor.tag_remove(tag, '1.0', 'end')
        resaltar(self.editor, fuente, RX_C)
        n = fuente.count('\n') + 1
        self.numeros.configure(state='normal', width=max(3, len(str(n))) + 1)
        self.numeros.delete('1.0', 'end')
        self.numeros.insert('1.0', '\n'.join(str(i) for i in range(1, n + 1)), 'der')
        self.numeros.configure(state='disabled')
        self.numeros.yview_moveto(self.editor.yview()[0])
        self._cursor_movido()

    # -- scroll sincronizado entre el editor y la numeración de líneas
    def _yset(self, a, b) -> None:
        self.scroll_v.set(a, b)
        self.numeros.yview_moveto(a)

    def _yview(self, *args) -> None:
        self.editor.yview(*args)
        self.numeros.yview(*args)

    def zoom(self, paso: int) -> None:
        actual = self.fuente.cget('size')
        i = min(range(len(TAMANOS_LETRA)), key=lambda k: abs(TAMANOS_LETRA[k] - actual))
        self.fuente.configure(size=TAMANOS_LETRA[max(0, min(len(TAMANOS_LETRA) - 1, i + paso))])

    # ============================================================ archivos
    def _confirmar_descartar(self) -> bool:
        if not self.modificado:
            return True
        r = messagebox.askyesnocancel('Cambios sin guardar', '¿Guardar los cambios del programa actual?')
        if r is None:
            return False
        return self.guardar() if r else True

    def _cargar(self, ruta: str) -> None:
        ruta_entrada = os.path.splitext(ruta)[0] + '.entrada'
        entrada = leer(ruta_entrada) if os.path.exists(ruta_entrada) else ''
        self.ruta = ruta
        self._poner_programa(leer(ruta), entrada)

    def nuevo(self) -> None:
        if self._confirmar_descartar():
            self.ruta = None
            self._poner_programa(PROGRAMA_NUEVO, '')
            self.compilar()

    def abrir(self) -> None:
        if not self._confirmar_descartar():
            return
        ruta = filedialog.askopenfilename(filetypes=[('Código C', '*.c *.h'), ('Todos', '*.*')])
        if ruta:
            self._cargar(ruta)
            self.compilar()

    def guardar(self) -> bool:
        ruta = self.ruta or filedialog.asksaveasfilename(defaultextension='.c', filetypes=[('Código C', '*.c')])
        if not ruta:
            return False
        with open(ruta, 'w', encoding='utf-8', newline='\n') as f:
            f.write(self.editor.get('1.0', 'end-1c'))
        self.ruta = ruta
        self._marcar_modificado(False)
        return True

    def cargar_ejemplo(self, ev=None) -> None:
        if not self._confirmar_descartar():
            return
        nombre, codigo, entrada = self.ejemplos[self.combo.current()]
        self.ruta = None
        self._poner_programa(codigo, entrada)
        self._marcar_modificado(False)
        self.titulo_editor.configure(text=f'Código fuente — ejemplo {nombre}')
        self.root.title(f'{nombre} — {NOMBRE_APP}')
        self.compilar()

    def exportar(self) -> None:
        if not self.resultado:
            return
        carpeta = filedialog.askdirectory(title='Carpeta donde guardar los archivos de cada fase')
        if not carpeta:
            return
        for nombre, texto in self.resultado.archivos.items():
            with open(os.path.join(carpeta, nombre), 'w', encoding='utf-8', newline='\n') as f:
                f.write(texto)
        messagebox.showinfo('Exportar', f'Se guardaron {len(self.resultado.archivos)} archivos en:\n{carpeta}')

    def salir(self) -> None:
        if self._confirmar_descartar():
            self.trabajo += 1               # detiene la ejecución en curso
            self.root.destroy()

    # ========================================================= compilación
    def programar_compilacion(self) -> None:
        """Recompila un momento después de la última tecla."""
        if self.pendiente:
            self.root.after_cancel(self.pendiente)
        self.pendiente = self.root.after(ESPERA_RECOMPILAR_MS, self.compilar)

    def compilar(self) -> None:
        """Compila (fases 1 a 7) y empieza a ejecutar el programa por tandas.

        La ejecución avanza PASOS_POR_TANDA instrucciones cada vez y devuelve el
        control a la ventana entre tanda y tanda: así la interfaz responde aunque
        el programa tenga un bucle infinito. Cada compilación nueva tiene un número;
        una ejecución cuyo número ya no es el último deja de avanzar sola.
        """
        if self.pendiente:
            self.root.after_cancel(self.pendiente)
            self.pendiente = None
        self.trabajo += 1
        numero = self.trabajo
        fuente = self.editor.get('1.0', 'end-1c')
        entrada = self.entrada.get('1.0', 'end-1c')
        inicio = time.perf_counter()
        try:
            self.resultado, vm = preparar(fuente, entrada)
        except Exception as ex:   # error interno inesperado
            self.estado.configure(text='✗ Error interno del compilador', fg=COLOR_ERROR)
            messagebox.showerror('Error interno del compilador', repr(ex))
            return
        self._marcar_problemas_en_editor(fuente)
        self._mostrar_problemas()
        self._mostrar_fases()
        self._cursor_movido()
        if vm is None:
            self._mostrar_salida()
            self._mostrar_estado(time.perf_counter() - inicio)
        else:
            self._mostrar_salida(ejecutando=True)
            self._ejecutar_tanda(numero, vm, inicio)

    def _ejecutar_tanda(self, numero: int, vm, inicio: float) -> None:
        if numero != self.trabajo:
            return                           # hubo una compilación más nueva: esta se abandona
        ejecucion = vm.avanzar(PASOS_POR_TANDA)
        if ejecucion is None:                # sigue corriendo
            segundos = time.perf_counter() - inicio
            if segundos > 0.3:
                self.estado.configure(text=f'⏳ Ejecutando… {segundos:.1f} s  (edita el código para detenerlo)',
                                      fg=COLOR_TENUE)
                self.mascota.animo('pensando')
            self.root.after_idle(lambda: self.root.after(0, self._ejecutar_tanda, numero, vm, inicio))
            return
        completar(self.resultado, ejecucion)
        self._mostrar_salida()
        self._mostrar_estado(time.perf_counter() - inicio)

    # ============================================================== vistas
    def _marcar_problemas_en_editor(self, fuente: str) -> None:
        self.editor.tag_remove('err', '1.0', 'end')
        self.editor.tag_remove('warn', '1.0', 'end')
        if fuente != self.editor.get('1.0', 'end-1c'):
            return          # el texto cambió mientras se compilaba: se marcará en la próxima
        lineas = fuente.split('\n')
        for d in self.resultado.diagnosticos:
            n = min(d.linea, len(lineas))
            texto = lineas[n - 1]
            if not texto:
                continue
            col = min(d.columna - 1, len(texto) - 1)
            fin = min(col + d.longitud, len(texto))
            self.editor.tag_add('err' if d.es_error else 'warn', f'{n}.{col}', f'{n}.{fin}')

    def _mostrar_problemas(self) -> None:
        r = self.resultado
        self.tabla.delete(*self.tabla.get_children())
        for i, d in enumerate(r.diagnosticos):
            tipo = '✗ error' if d.es_error else '⚠ aviso'
            self.tabla.insert('', 'end', iid=str(i), tags=(d.severidad,),
                              values=(tipo, f'{d.linea}:{d.columna}', d.fase, d.mensaje))
        if not r.diagnosticos:
            self.tabla.insert('', 'end', iid='ok', tags=('ok',),
                              values=('✓', '', '', 'Sin errores ni avisos   =^.^='))
        partes = []
        if r.errores:
            partes.append(f'{r.errores} error' + ('es' if r.errores > 1 else ''))
        if r.avisos:
            partes.append(f'{r.avisos} aviso' + ('s' if r.avisos > 1 else ''))
        self.titulo_problemas.configure(text='Problemas' + (f" — {', '.join(partes)}" if partes else ''))

    def _mostrar_salida(self, ejecutando: bool = False) -> None:
        r = self.resultado
        s = self.salida
        s.configure(state='normal')
        s.delete('1.0', 'end')
        texto = r.archivos.get('salida.txt')
        if ejecutando:
            s.insert('end', 'Ejecutando…', 'tenue')
        elif texto is None:
            s.insert('end', gatitos.GATO_DORMIDO + '\n'
                            'El programa no se ejecutó porque tiene errores de compilación.\n'
                            'Revisa el panel de Problemas (clic en un error para ir a su línea).', 'tenue')
        else:
            cuerpo, _, final = texto.rpartition('\n[')
            s.insert('end', cuerpo + '\n')
            etiqueta = 'fin_error' if r.error_ejecucion else 'fin_ok'
            s.insert('end', '[' + final, etiqueta)
        s.configure(state='disabled')
        s.see('end')

    def _mostrar_fases(self) -> None:
        archivos = self.resultado.archivos
        for archivo, visor in self.visores.items():
            if archivo in archivos:
                poner_texto(visor, archivos[archivo], LENGUAJE[archivo])
            else:
                poner_texto(visor, '(Esta fase no se ejecutó: una fase anterior encontró errores.)')

    def _mostrar_estado(self, segundos: float) -> None:
        r = self.resultado
        if r.errores:
            self.estado.configure(text=f"✗ No compila: {r.errores} error{'es' if r.errores > 1 else ''}",
                                  fg=COLOR_ERROR)
            self.mascota.animo('triste')
        elif r.error_ejecucion:
            self.estado.configure(text='⚠ Compiló, pero falló al ejecutarse', fg=COLOR_AVISO)
            self.mascota.animo('sorprendido')
        else:
            avisos = f" · {r.avisos} aviso{'s' if r.avisos > 1 else ''}" if r.avisos else ''
            duracion = f'{segundos * 1000:.0f} ms' if segundos < 1 else f'{segundos:.1f} s'
            self.estado.configure(text=f'✓ Compilado y ejecutado en {duracion}{avisos}', fg=COLOR_OK)
            self.mascota.animo('normal' if r.avisos else 'feliz')

    def _mostrar_consejo(self, consejo: str) -> None:
        self.pista.configure(text=consejo)

    def ir_a_problema(self, ev=None) -> None:
        sel = self.tabla.selection()
        if not sel or sel[0] == 'ok':
            return
        d = self.resultado.diagnosticos[int(sel[0])]
        inicio = f'{d.linea}.{max(d.columna - 1, 0)}'
        self.editor.focus_set()
        self.editor.tag_remove('sel', '1.0', 'end')
        self.editor.tag_add('sel', inicio, f'{inicio}+{d.longitud}c')
        self.editor.mark_set('insert', inicio)
        self.editor.see(inicio)
        self._cursor_movido()


def activar_dpi_en_windows() -> None:
    """Texto nítido en pantallas con escalado (125 %, 150 %...), como hace IDLE."""
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def poner_icono(root: tk.Tk) -> None:
    """El ícono de gatito para la ventana (y la barra de tareas)."""
    try:
        root._iconos = [gatitos.icono_gato(root, 64), gatitos.icono_gato(root, 32)]   # guardar la referencia
        root.iconphoto(True, *root._iconos)
    except tk.TclError:
        pass


def iniciar(archivo: Optional[str] = None, bienvenida: bool = True) -> None:
    activar_dpi_en_windows()
    root = tk.Tk()
    root.withdraw()                     # la ventana principal se muestra al terminar la bienvenida
    poner_icono(root)
    if bienvenida:
        gatitos.PantallaBienvenida(root, al_terminar=root.deiconify, escala=root.winfo_fpixels('1i') / 96)
        root.update()                   # que la bienvenida aparezca mientras se arma la ventana
    App(root, archivo)
    if not bienvenida:
        root.deiconify()
    root.mainloop()
