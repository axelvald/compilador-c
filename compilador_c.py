#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KING$ III COMPILER: compilador de C (escrito en Python, interfaz con tkinter)

Fases:  léxico -> sintáctico (AST) -> semántico (símbolos, tipos y flujo) ->
        código intermedio (3 direcciones) -> optimización -> ensamblador de
        máquina de pila -> código máquina (bytes) -> ejecución en una máquina virtual.

El código está en el paquete `compilador/` (un módulo por fase); este archivo
solo es el punto de entrada.

Uso:
    python compilador_c.py                      # abre la interfaz gráfica
    python compilador_c.py programa.c           # abre la GUI con ese archivo
    python compilador_c.py programa.c -o salida # modo consola: genera los archivos en 'salida/'
"""
from compilador import compilar  # noqa: F401  (re-exportado por comodidad)
from compilador.cli import main

if __name__ == '__main__':
    main()
