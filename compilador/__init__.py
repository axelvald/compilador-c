"""KING$ III COMPILER: compilador de C escrito en Python.

Fases:  léxico -> sintáctico (AST) -> semántico (símbolos, tipos y flujo) ->
        código intermedio (3 direcciones) -> optimización -> ensamblador de
        máquina de pila -> código máquina (bytes) -> ejecución en una máquina virtual.

Módulos (uno por fase):
    lexico, sintactico, semantico, intermedio, ensamblador, maquina
    pipeline  -> compilar(): encadena las fases y genera los archivos
    arbol     -> nodos del AST;  comun -> tokens, diagnósticos y aritmética de C
    gui, cli  -> interfaz gráfica (tkinter) y modo consola
"""
from .pipeline import ARCHIVOS, ArchivoGenerado, Resultado, compilar

__all__ = ['ARCHIVOS', 'ArchivoGenerado', 'Resultado', 'compilar']
