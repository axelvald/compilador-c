"""Gatitos: la mascota del compilador.

Todo se dibuja con figuras del Canvas de tkinter (óvalos, polígonos, arcos y
líneas), sin imágenes externas:

  dibujar_gato()       un gatito con distintos pelajes y estados de ánimo
  Mascota              el gatito de la barra de estado, que reacciona a la compilación
  PantallaBienvenida   la pantalla de carga con tres gatitos
  icono_gato()         el ícono de la ventana, pintado píxel a píxel
"""
from __future__ import annotations

import math
import random
import tkinter as tk
from typing import Callable, Optional

from .comun import NOMBRE_APP

ROSA = '#f28da6'
CHAPETES = '#f7b6c2'
LAGRIMA = '#7cc4f0'

PELAJES = {
    #            pelo        borde       orejas      panza       franjas     ojos        pupila      líneas
    'naranja': ('#f4a261', '#c9733a', '#f9c9a8', '#fde3cb', '#dd8a52', '#2d2a32', None, '#5a3a2a'),
    'gris': ('#a9b3bf', '#6f7b88', '#f3c6cf', '#e4e8ec', '#8a96a4', '#2d2a32', None, '#3c4048'),
    'negro': ('#4a4a52', '#26262c', '#f3a6b8', '#5c5c66', None, '#f2d85b', '#26262c', '#f0e6d8'),
    'blanco': ('#fbfbf8', '#b9b4aa', '#f7c1cc', '#ffffff', None, '#5b8fd6', '#1f2a44', '#4a4550'),
}
ANIMOS = ('normal', 'feliz', 'triste', 'sorprendido', 'pensando', 'durmiendo', 'parpadeo')

CONSEJOS = (
    'Miau: con F5 se vuelve a compilar y ejecutar al instante.',
    'Miau: Ctrl + rueda del ratón agranda la letra (ideal para el proyector).',
    'Miau: haz clic en un problema y te llevo a su línea.',
    'Miau: los datos que lee scanf se escriben en el cuadro Entrada.',
    'Miau: en la pestaña 5 · Optimizado se ve cómo 2 * 3 se convierte en 6.',
    'Miau: si un programa no termina, edita el código y lo detengo yo.',
    'Miau: pon el cursor sobre un subrayado y te digo qué le pasa.',
    'Miau: ¿bucle infinito? A los 10 millones de pasos lo paro.',
    'Miau: los ejemplos que usan scanf traen su entrada lista.',
    'Miau: Ctrl+S guarda, Ctrl+O abre y Ctrl+N empieza un programa nuevo.',
)

GATO_DORMIDO = ('  /\\_/\\\n'
                ' ( -.- )  zZ\n'
                '  > ^ <\n')


def dibujar_gato(c: tk.Canvas, x: float, y: float, r: float, pelaje: str = 'naranja', animo: str = 'normal',
                 cuerpo: bool = False, cola: float = 0.0, etiqueta: str = 'gato') -> None:
    """Dibuja un gatito con la cabeza centrada en (x, y) y radio r.

    cuerpo: además de la cabeza, el gatito sentado (el cuerpo cae hacia abajo, hasta y + 2.5 r).
    cola:   entre -1 y 1, inclina la punta de la cola (para animarla).
    """
    pelo, borde, orejas, panza, franjas, ojos, pupila, linea = PELAJES[pelaje]
    t = (etiqueta,)
    g = max(1.0, r * 0.07)                      # grosor de los contornos

    def ovalo(cx, cy, rx, ry, **opciones):
        c.create_oval(cx - rx, cy - ry, cx + rx, cy + ry, tags=t, **opciones)

    def arco(cx, cy, rx, ry, inicio, **opciones):
        c.create_arc(cx - rx, cy - ry, cx + rx, cy + ry, start=inicio, extent=180, style='arc', tags=t,
                     **opciones)

    if cuerpo:
        puntos = (x + 0.55 * r, y + 2.25 * r, x + 1.35 * r, y + 2.3 * r,
                  x + (1.6 + 0.2 * cola) * r, y + 1.75 * r, x + (1.3 + 0.45 * cola) * r, y + 1.15 * r)
        c.create_line(*puntos, smooth=True, width=0.26 * r, fill=borde, capstyle='round', tags=t)
        c.create_line(*puntos, smooth=True, width=0.26 * r - 2 * g, fill=pelo, capstyle='round', tags=t)
        ovalo(x, y + 1.5 * r, 0.85 * r, 0.95 * r, fill=pelo, outline=borde, width=g)
        ovalo(x, y + 1.7 * r, 0.45 * r, 0.62 * r, fill=panza, outline='')
        for s in (-1, 1):
            ovalo(x + s * 0.33 * r, y + 2.36 * r, 0.22 * r, 0.14 * r, fill=pelo, outline=borde, width=g)

    for s in (-1, 1):                           # orejas (detrás de la cabeza)
        c.create_polygon(x + s * 0.95 * r, y - 0.2 * r, x + s * 0.82 * r, y - 1.12 * r, x + s * 0.22 * r,
                         y - 0.78 * r, fill=pelo, outline=borde, width=g, joinstyle='round', tags=t)
        c.create_polygon(x + s * 0.8 * r, y - 0.36 * r, x + s * 0.74 * r, y - 0.9 * r, x + s * 0.42 * r,
                         y - 0.7 * r, fill=orejas, outline='', tags=t)
    ovalo(x, y, r, 0.82 * r, fill=pelo, outline=borde, width=g)                  # cabeza
    if franjas:
        for dx in (-0.22, 0.0, 0.22):
            c.create_line(x + dx * r, y - 0.79 * r, x + dx * 0.75 * r, y - 0.55 * r, fill=franjas,
                          width=1.5 * g, capstyle='round', tags=t)
    for s in (-1, 1):
        ovalo(x + s * 0.6 * r, y + 0.3 * r, 0.14 * r, 0.09 * r, fill=CHAPETES, outline='')

    # ojos
    ey = y - 0.02 * r
    for s in (-1, 1):
        ex = x + s * 0.38 * r
        if animo == 'feliz':
            arco(ex, ey + 0.06 * r, 0.14 * r, 0.12 * r, 0, outline=linea, width=1.6 * g)
        elif animo in ('durmiendo', 'parpadeo'):
            arco(ex, ey - 0.04 * r, 0.14 * r, 0.11 * r, 180, outline=linea, width=1.6 * g)
        else:
            grande = animo == 'sorprendido'
            rx, ry = (0.17, 0.19) if grande else (0.13, 0.17)
            mira_arriba = -0.05 * r if animo == 'pensando' else 0
            ovalo(ex, ey, rx * r, ry * r, fill=ojos, outline='')
            if pupila:
                ovalo(ex, ey + mira_arriba, 0.05 * r, ry * 0.8 * r, fill=pupila, outline='')
            ovalo(ex + 0.045 * r, ey - 0.06 * r + mira_arriba, 0.05 * r, 0.05 * r, fill='#ffffff', outline='')
            if animo == 'triste':           # cejas caídas hacia afuera
                c.create_line(ex - s * 0.15 * r, ey - 0.34 * r, ex + s * 0.15 * r, ey - 0.23 * r, fill=linea,
                              width=1.3 * g, capstyle='round', tags=t)

    # nariz y boca
    c.create_polygon(x - 0.09 * r, y + 0.16 * r, x + 0.09 * r, y + 0.16 * r, x, y + 0.26 * r, fill=ROSA,
                     outline=ROSA, joinstyle='round', tags=t)
    if animo == 'triste':
        arco(x, y + 0.44 * r, 0.12 * r, 0.08 * r, 0, outline=linea, width=1.2 * g)
        ovalo(x + 0.47 * r, y + 0.2 * r, 0.05 * r, 0.08 * r, fill=LAGRIMA, outline='')
    elif animo == 'sorprendido':
        ovalo(x, y + 0.4 * r, 0.07 * r, 0.09 * r, fill='#c24d6b', outline='')
    else:
        for s in (-1, 1):                       # boquita en forma de ω
            arco(x + s * 0.08 * r, y + 0.27 * r, 0.08 * r, 0.08 * r, 180, outline=linea, width=1.2 * g)

    for s in (-1, 1):                           # bigotes
        for dy in (-0.04, 0.08):
            c.create_line(x + s * 0.5 * r, y + (0.22 + dy) * r, x + s * 1.2 * r, y + (0.17 + 2.2 * dy) * r,
                          fill=borde, width=max(1.0, 0.7 * g), tags=t)

    if animo == 'durmiendo':
        for i, (dx, dy, tam) in enumerate(((1.08, -0.7, 0.32), (1.38, -1.05, 0.42))):
            c.create_text(x + dx * r, y + dy * r, text='zZ'[i], fill='#7a8aa8',
                          font=('TkDefaultFont', -max(6, int(tam * r)), 'bold'), tags=t)
    elif animo == 'pensando':
        for i in range(3):
            ovalo(x + (1.0 + 0.22 * i) * r, y - (0.6 + 0.2 * i) * r, 0.05 * r * (1 + 0.4 * i),
                  0.05 * r * (1 + 0.4 * i), fill='#9aa5b4', outline='')


def dibujar_huella(c: tk.Canvas, x: float, y: float, r: float, color: str, etiqueta: str = 'huella') -> None:
    """Una huellita de gato: una almohadilla y cuatro deditos."""
    c.create_oval(x - 0.55 * r, y - 0.2 * r, x + 0.55 * r, y + 0.65 * r, fill=color, outline='', tags=etiqueta)
    for dx, dy in ((-0.62, -0.3), (-0.22, -0.68), (0.22, -0.68), (0.62, -0.3)):
        c.create_oval(x + (dx - 0.2) * r, y + (dy - 0.26) * r, x + (dx + 0.2) * r, y + (dy + 0.26) * r,
                      fill=color, outline='', tags=etiqueta)


# ===================================================================== mascota
class Mascota:
    """El gatito de la barra de estado. Cambia de ánimo según la compilación,
    parpadea de vez en cuando y, al hacerle clic, da un consejo."""

    def __init__(self, padre, fondo: str, escala: float = 1.0,
                 al_hacer_clic: Optional[Callable[[str], None]] = None):
        self.r = 11 * escala
        ancho, alto = int(2.6 * self.r), int(2.15 * self.r)
        self.canvas = tk.Canvas(padre, width=ancho, height=alto, background=fondo, highlightthickness=0,
                                cursor='hand2')
        self.x, self.y = ancho / 2, 1.2 * self.r
        self.estado = 'normal'
        self.al_hacer_clic = al_hacer_clic
        self.consejos = list(CONSEJOS)
        random.shuffle(self.consejos)
        self.canvas.bind('<Button-1>', self._clic)
        self._dibujar(self.estado)
        self._programar_parpadeo()

    def animo(self, estado: str) -> None:
        if estado != self.estado:
            self.estado = estado
            self._dibujar(estado)

    def _dibujar(self, estado: str) -> None:
        try:
            self.canvas.delete('all')
            dibujar_gato(self.canvas, self.x, self.y, self.r, 'naranja', estado)
        except tk.TclError:          # la ventana ya se cerró
            pass

    def _programar_parpadeo(self) -> None:
        try:
            self.canvas.after(random.randint(2500, 6000), self._parpadear)
        except tk.TclError:
            pass

    def _parpadear(self) -> None:
        if self.estado in ('normal', 'pensando', 'triste', 'sorprendido'):
            self._dibujar('parpadeo')
            try:
                self.canvas.after(140, lambda: self._dibujar(self.estado))
            except tk.TclError:
                return
        self._programar_parpadeo()

    def _clic(self, ev=None) -> None:
        consejo = self.consejos.pop(0)
        self.consejos.append(consejo)
        self._dibujar('feliz')                       # un momento contento por la atención
        try:
            self.canvas.after(900, lambda: self._dibujar(self.estado))
        except tk.TclError:
            pass
        if self.al_hacer_clic:
            self.al_hacer_clic(consejo)


# ============================================================ pantalla inicial
class PantallaBienvenida:
    """Pantalla de carga con tres gatitos. Se cierra sola o con un clic."""

    MENSAJES = (
        'Afilando las garras del analizador léxico…',
        'Desenredando el árbol sintáctico como un ovillo…',
        'Contando ovillos en la tabla de símbolos…',
        'Acomodando cojines en la máquina de pila…',
        '¡Listo! Miau.',
    )
    GATOS = (('gris', 0.29, 0.78, 'normal'), ('naranja', 0.5, 1.0, 'feliz'), ('negro', 0.71, 0.78, 'normal'))
    MS_POR_PASO = 900       # tiempo entre mensaje y mensaje
    MS_FINAL = 2200         # pausa con los tres gatitos felices antes de cerrar

    def __init__(self, root: tk.Tk, al_terminar: Callable[[], None], escala: float = 1.0):
        self.al_terminar = al_terminar
        self.terminado = False
        self.paso = 0
        self.top = top = tk.Toplevel(root)
        top.overrideredirect(True)
        try:
            top.attributes('-topmost', True)
        except tk.TclError:
            pass
        self.ancho, self.alto = int(600 * escala), int(400 * escala)
        x = (top.winfo_screenwidth() - self.ancho) // 2
        y = (top.winfo_screenheight() - self.alto) // 2
        top.geometry(f'{self.ancho}x{self.alto}+{x}+{y}')
        self.c = c = tk.Canvas(top, width=self.ancho, height=self.alto, background='#fff8ef', highlightthickness=0,
                               cursor='hand2')
        c.pack()
        self.e = escala
        w, h = self.ancho, self.alto
        c.create_rectangle(1, 1, w - 2, h - 2, outline='#f0cfa8', width=2)
        c.create_text(w / 2, 46 * escala, text=NOMBRE_APP, fill='#3b2f2a',
                      font=('TkDefaultFont', -int(30 * escala), 'bold'))
        c.create_text(w / 2, 82 * escala, text='De tu código a bytes en 8 fases… con gatitos', fill='#8a6f5a',
                      font=('TkDefaultFont', -int(15 * escala)))
        self.piso = 292 * escala
        c.create_line(w * 0.14, self.piso + 2 * escala, w * 0.86, self.piso + 2 * escala, fill='#ecd3b8',
                      width=3 * escala, capstyle='round')
        self.texto = c.create_text(w / 2, 328 * escala, text='', fill='#6b5a4e',
                                   font=('TkDefaultFont', -int(15 * escala)))
        c.create_text(w - 12 * escala, h - 12 * escala, text='clic para continuar', anchor='se', fill='#c4ab95',
                      font=('TkDefaultFont', -int(11 * escala)))
        c.bind('<Button-1>', lambda e: self.terminar())
        self._dibujar_gatos()
        self._tick()

    def _dibujar_gatos(self, parpadea: Optional[int] = None, todos_felices: bool = False) -> None:
        self.c.delete('gatos')
        for i, (pelaje, fx, tam, animo) in enumerate(self.GATOS):
            r = 40 * self.e * tam
            if todos_felices:
                animo = 'feliz'
            elif i == parpadea:
                animo = 'parpadeo'
            dibujar_gato(self.c, self.ancho * fx, self.piso - 2.5 * r, r, pelaje, animo, cuerpo=True,
                         cola=math.sin(self.paso * 1.7 + i * 2.1), etiqueta='gatos')

    def _tick(self) -> None:
        if self.terminado:
            return
        n = len(self.MENSAJES)
        if self.paso < n:
            self.c.itemconfigure(self.texto, text=self.MENSAJES[self.paso])
            separacion = 34 * self.e
            x0 = self.ancho / 2 - separacion * (n - 1) / 2
            dibujar_huella(self.c, x0 + self.paso * separacion, 362 * self.e, 9 * self.e, '#e9a774')
            final = self.paso == n - 1
            self._dibujar_gatos(parpadea=random.choice((None, 0, 2)), todos_felices=final)
            if final:
                cx, cy = self.ancho * 0.5 + 92 * self.e, self.piso - 152 * self.e
                self.c.create_oval(cx - 34 * self.e, cy - 16 * self.e, cx + 34 * self.e, cy + 16 * self.e,
                                   fill='#ffffff', outline='#ecd3b8', width=2)
                self.c.create_text(cx, cy, text='¡miau!', fill='#c9733a',
                                   font=('TkDefaultFont', -int(15 * self.e), 'bold'))
        self.paso += 1
        if self.paso > n:
            self.terminar()
        else:
            espera = self.MS_FINAL if self.paso == n else self.MS_POR_PASO
            self.top.after(espera, self._tick)

    def terminar(self) -> None:
        if self.terminado:
            return
        self.terminado = True
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.al_terminar()


# ======================================================================= ícono
def _en_triangulo(px, py, a, b, c) -> bool:
    def lado(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
    d1, d2, d3 = lado((px, py), a, b), lado((px, py), b, c), lado((px, py), c, a)
    negativo, positivo = d1 < 0 or d2 < 0 or d3 < 0, d1 > 0 or d2 > 0 or d3 > 0
    return not (negativo and positivo)


def _color_icono(u: float, v: float) -> Optional[str]:
    """Color del píxel (u, v) del ícono, con u y v entre -1 y 1; None = transparente."""
    for s in (-1, 1):
        if ((u - s * 0.32) / 0.12) ** 2 + ((v - 0.14) / 0.17) ** 2 <= 1:
            return '#2d2a32'                                             # ojos
    if 0.3 <= v <= 0.42 and abs(u) <= (0.42 - v) * 1.1:
        return ROSA                                                      # nariz
    elipse = (u / 0.88) ** 2 + ((v - 0.2) / 0.72) ** 2
    if elipse <= 1:
        return '#c9733a' if elipse > 0.8 else '#f4a261'                  # cabeza con contorno
    for s in (-1, 1):
        if _en_triangulo(u, v, (s * 0.68, -0.12), (s * 0.62, -0.62), (s * 0.34, -0.42)):
            return '#f9c9a8'                                             # interior de la oreja
        if _en_triangulo(u, v, (s * 0.9, 0.0), (s * 0.76, -0.9), (s * 0.18, -0.42)):
            return '#c9733a'                                             # oreja
    return None


def icono_gato(master, tam: int = 32) -> tk.PhotoImage:
    """El ícono de la ventana: una carita de gato pintada píxel a píxel."""
    img = tk.PhotoImage(master=master, width=tam, height=tam)
    for py in range(tam):
        for px in range(tam):
            color = _color_icono((px + 0.5) / tam * 2 - 1, (py + 0.5) / tam * 2 - 1)
            if color:
                img.put(color, to=(px, py))
    return img
