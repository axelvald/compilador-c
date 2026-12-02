"""Pruebas de KING$ III COMPILER.

Ejecutar desde la raíz del proyecto:
    python -m unittest discover -s tests -v
(también funcionan con pytest si está instalado)
"""
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from compilador import compilar  # noqa: E402
from compilador import ensamblador, intermedio, lexico, maquina, semantico, sintactico  # noqa: E402
from compilador.comun import Diagnosticos  # noqa: E402

TRAILER = re.compile(r'\n\[proceso terminado con código (-?\d+)\]$')


def ejecutar(src, entrada=''):
    """Compila y ejecuta; devuelve (salida_del_programa, código_de_salida)."""
    r = compilar(src, entrada)
    errores = [d.mensaje for d in r.diagnosticos if d.es_error]
    if errores:
        raise AssertionError(f'el programa no compiló: {errores}')
    texto = r.archivos['salida.txt']
    m = TRAILER.search(texto)
    if not m:
        raise AssertionError(f'la ejecución falló: {texto!r}')
    return texto[:m.start()], int(m.group(1))


def ejecutar_pipeline(src, optimizar, entrada=''):
    """Ejecuta el programa con o sin optimizar, encadenando las fases a mano."""
    diag = Diagnosticos()
    programa = sintactico.analizar(lexico.analizar(src, diag), diag)
    semantico.analizar(programa, diag)
    assert not diag.hay_errores, diag.lista
    ens = ensamblador.ensamblar(intermedio.generar(programa, optimizar))
    return maquina.ejecutar(ens, entrada).texto


def mensajes(src, severidad=None):
    return [d.mensaje for d in compilar(src).diagnosticos if severidad is None or d.severidad == severidad]


def avisos(src):
    return mensajes(src, 'aviso')


def leer_ejemplo(nombre):
    with open(os.path.join(RAIZ, 'ejemplos', nombre), encoding='utf-8') as f:
        return f.read()


def entrada_de_ejemplo(nombre):
    """Contenido del archivo .entrada que acompaña a un ejemplo ('' si no tiene)."""
    archivo = nombre[:-2] + '.entrada'
    existe = os.path.exists(os.path.join(RAIZ, 'ejemplos', archivo))
    return leer_ejemplo(archivo) if existe else ''


def ejemplos_c():
    return sorted(n for n in os.listdir(os.path.join(RAIZ, 'ejemplos')) if n.endswith('.c'))


# ----------------------------------------------------------------------
class TestEjemplos(unittest.TestCase):
    def test_fibonacci(self):
        out, rc = ejecutar(leer_ejemplo('01_fibonacci.c'))
        fibs = [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
        esperado = ''.join(f'fib({i}) = {f}\n' for i, f in enumerate(fibs)) + f'suma = {sum(fibs) * 2 + 12}\n'
        self.assertEqual(out, esperado)
        self.assertEqual(rc, 0)

    def test_globales_while(self):
        out, rc = ejecutar(leer_ejemplo('04_globales_while.c'))
        self.assertEqual(out, 'pares: 5 de 10\n')
        self.assertEqual(rc, 5)

    def test_errores_semanticos(self):
        r = compilar(leer_ejemplo('02_errores_semanticos.c'))
        msgs = ' | '.join(d.mensaje for d in r.diagnosticos)
        for fragmento in ("'z' no declarada", "redeclaración de 'x'", "'suma' espera 2",
                          'valor void', 'división entre cero', "'y' se usa sin haberse inicializado"):
            self.assertIn(fragmento, msgs)
        self.assertEqual((r.errores, r.avisos), (5, 1))
        self.assertNotIn('salida.txt', r.archivos)

    def test_errores_lexicos_sintacticos(self):
        r = compilar(leer_ejemplo('03_errores_lexicos_sintacticos.c'))
        # exactamente los 3 errores reales, sin errores "en cascada"
        self.assertEqual([(d.fase, d.linea, d.columna) for d in r.diagnosticos],
                         [('léxico', 3, 17), ('sintáctico', 2, 11), ('sintáctico', 4, 17)])

    def test_ejemplos_demostrativos(self):
        casos = {
            '05_primos.c': ('2 3 5 7 11 13 17 19 23 29 31 37 41 43 47 \nhay 15 primos menores que 50\n', 15),
            '06_hanoi.c': ('mover disco 1 de A a C\nmover disco 2 de A a B\nmover disco 1 de C a B\n'
                           'mover disco 3 de A a C\nmover disco 1 de B a A\nmover disco 2 de B a C\n'
                           'mover disco 1 de A a C\ntotal: 7 movimientos (2^3 - 1)\n', 0),
            '07_mcd_mcm.c': ('mcd(84, 36) = 12\nmcm(4, 6)   = 12\nmcm(21, 6)  = 42\n', 0),
            '08_piramide.c': ('    *\n   ***\n  *****\n *******\n*********\n', 0),
            '09_collatz.c': ('entre 1 y 30, el que más tarda es 27: 111 pasos\n', 0),
            '10_aritmetica_de_c.c': ('int:  2147483647 + 1 = -2147483648   (desborda a 32 bits)\n'
                                     'div:  -7 / 2 = -3, -7 % 2 = -1   (trunca hacia cero)\n'
                                     'char: 127 + 1 = -128   (desborda a 8 bits)\n'
                                     "char: 'A' + 2 = C\n", 0),
        }
        for nombre, esperado in casos.items():
            with self.subTest(ejemplo=nombre):
                self.assertEqual(ejecutar(leer_ejemplo(nombre)), esperado)
                self.assertEqual(compilar(leer_ejemplo(nombre)).avisos, 0)

    def test_ejemplo_avisos_de_flujo(self):
        r = compilar(leer_ejemplo('11_avisos_de_flujo.c'))
        self.assertEqual(r.errores, 0)
        self.assertEqual([d.linea for d in r.diagnosticos], [2, 11])
        self.assertTrue(r.archivos['salida.txt'].startswith('x = 0\n'))

    def test_ejemplo_error_en_ejecucion(self):
        r = compilar(leer_ejemplo('12_error_en_ejecucion.c'))
        self.assertEqual(r.errores, 0)
        self.assertTrue(r.error_ejecucion)
        self.assertEqual(r.archivos['salida.txt'],
                         '12 / 3 = 4\n12 / 2 = 6\n12 / 1 = 12\n\n[error en ejecución: división entre cero]')

    def test_ejemplos_con_arreglos_y_scanf(self):
        casos = {
            '13_ordenamiento_burbuja.c': '8 números ordenados: 1 3 7 19 23 42 56 88\n',
            '14_busqueda_binaria.c': ('23 es el primo número 9\n4 no está en la lista\n'
                                      '47 es el primo número 15\n91 no está en la lista\n'),
            '15_criba.c': ('2 3 5 7 11 13 17 19 23 29 31 37 41 43 47 53 59 61 67 71 73 79 83 89 97 \n'
                           '25 primos entre 2 y 100\n'),
            '16_adivina_el_numero.c': ('Pensé un número del 1 al 100.\n50: es mayor\n75: es menor\n'
                                       '62: es menor\n56: es mayor\n59: ¡correcto! en 5 intentos\n'),
            '18_gatitos.c': (' /\\_/\\   ' * 6 + '\n'
                             '( o.o )  ( ^.^ )  ( -.- )  ( *.* )  ( O.O )  ( u.u )  \n'
                             ' > w <    > v <    > w <    > o <    > w <    > 3 <   \n'
                             '\n6 gatitos listos para compilar. Miau.\n'),
        }
        for nombre, esperado in casos.items():
            with self.subTest(ejemplo=nombre):
                self.assertEqual(ejecutar(leer_ejemplo(nombre), entrada_de_ejemplo(nombre)), (esperado, 0))

    def test_ejemplo_fuera_de_rango(self):
        r = compilar(leer_ejemplo('17_fuera_de_rango.c'))
        self.assertEqual(r.errores, 0)
        self.assertTrue(r.error_ejecucion)
        self.assertIn('notas[4] = 6\n', r.archivos['salida.txt'])
        self.assertIn('índice 5 fuera del arreglo (tamaño 5', r.archivos['salida.txt'])

    def test_todos_los_ejemplos_compilan_sin_errores_internos(self):
        for nombre in ejemplos_c():
            with self.subTest(ejemplo=nombre):
                r = compilar(leer_ejemplo(nombre), entrada_de_ejemplo(nombre))
                self.assertNotIn('error interno', r.archivos.get('salida.txt', ''))

    def test_genera_todos_los_archivos(self):
        r = compilar(leer_ejemplo('01_fibonacci.c'))
        self.assertEqual(len(r.archivos), 9)


# ----------------------------------------------------------------------
class TestSemanticaC(unittest.TestCase):
    """Regresiones de los errores de generación de código de la auditoría."""

    def test_posfijo_devuelve_valor_anterior(self):
        out, _ = ejecutar(r'int main(){int i=5; int a=i++; int j=5; int b=j--; '
                          r'printf("%d %d %d %d\n",a,i,b,j); return 0;}')
        self.assertEqual(out, '5 6 5 4\n')

    def test_posfijo_en_argumento_y_condicion(self):
        out, _ = ejecutar(r'int main(){int i=0; int n=0; while(i++ < 3) n += 1; '
                          r'printf("%d %d\n", n, i); return 0;}')
        self.assertEqual(out, '3 4\n')

    def test_posfijo_como_sentencia_y_en_for(self):
        out, _ = ejecutar(r'int main(){int s=0; int i; for(i=0;i<4;i++) s+=i; i--; '
                          r'printf("%d %d\n", s, i); return 0;}')
        self.assertEqual(out, '6 3\n')

    def test_variable_con_guion_bajo_no_es_temporal(self):
        out, _ = ejecutar(r'int main(){int b=3; int c=4; int _a; int x; _a=b+c; x=_a; '
                          r'printf("%d %d\n",x,_a); return 0;}')
        self.assertEqual(out, '7 7\n')

    def test_variable_llamada_como_temporal(self):
        out, _ = ejecutar(r'int main(){int _t1=10; int y=2; int z=(y*3)+_t1; printf("%d\n",z); return 0;}')
        self.assertEqual(out, '16\n')

    def test_funcion_llamada_como_etiqueta(self):
        out, _ = ejecutar(r'int L1(){return 42;} int L2(){return 1;} '
                          r'int main(){int i=0; while(i<2){if(i) i=i+L2(); else i++;} '
                          r'printf("%d\n",L1()); return 0;}')
        self.assertEqual(out, '42\n')

    def test_sombreado_de_variables(self):
        out, _ = ejecutar(r'int x=1; int main(){int x=2; {int x=3; printf("%d ",x);} '
                          r'printf("%d\n",x); return 0;}')
        self.assertEqual(out, '3 2\n')

    def test_aritmetica_32_bits_y_division_truncada(self):
        out, _ = ejecutar(r'int main(){int m=2147483647; printf("%d %d %d %d\n", m+1, -7/2, -7%2, 7%-2); '
                          r'return 0;}')
        self.assertEqual(out, '-2147483648 -3 -1 1\n')

    def test_cortocircuito(self):
        out, _ = ejecutar(r'int n=0; int f(){n+=1; return 1;} '
                          r'int main(){int a = 0 && f(); int b = 1 || f(); printf("%d %d %d\n",a,b,n); return 0;}')
        self.assertEqual(out, '0 1 0\n')

    def test_printf_porcentaje_literal(self):
        out, _ = ejecutar(r'int main(){printf("100%%d %d%%\n", 5); return 0;}')
        self.assertEqual(out, '100%d 5%\n')

    def test_printf_caracter(self):
        out, _ = ejecutar(r'''int main(){printf("%c%c\n", 'o', 107); return 0;}''')
        self.assertEqual(out, 'ok\n')

    def test_funcion_definida_despues_de_usarse(self):
        self.assertEqual(ejecutar('int main(){return doble(21);} int doble(int x){return x*2;}')[1], 42)


# ----------------------------------------------------------------------
class TestChar(unittest.TestCase):
    """char es un entero de 8 bits con signo: se trunca al guardarse."""

    def test_inicializacion_y_asignacion(self):
        out, _ = ejecutar(r'int main(){char c=300; char d; d = 200; printf("%d %d\n",c,d); return 0;}')
        self.assertEqual(out, '44 -56\n')

    def test_desbordamiento_con_incremento(self):
        out, _ = ejecutar(r'int main(){char c=127; c++; char d=100; d += 200; printf("%d %d\n",c,d); return 0;}')
        self.assertEqual(out, '-128 44\n')

    def test_parametro_retorno_y_global(self):
        out, _ = ejecutar(r'char g = 255; char f(int x){return x;} int h(char c){return c;} '
                          r'int main(){printf("%d %d %d\n", g, f(200), h(257)); return 0;}')
        self.assertEqual(out, '-1 -56 1\n')

    def test_int_no_se_trunca(self):
        out, _ = ejecutar(r'int main(){char c=100; int x = c * 10; printf("%d\n", x); return 0;}')
        self.assertEqual(out, '1000\n')

    def test_printf_c_con_negativo(self):
        out, _ = ejecutar(r'int main(){printf("%c\n", -191); return 0;}')
        self.assertEqual(out, 'A\n')


# ----------------------------------------------------------------------
class TestFlujo(unittest.TestCase):
    """Aviso de variable no inicializada según los caminos del programa."""

    AVISO_Y = "'y' se usa sin haberse inicializado"

    def test_asignada_solo_en_una_rama(self):
        self.assertIn(self.AVISO_Y, avisos('int main(){int y; int c=0; if(c) y=1; return y;}'))

    def test_asignada_en_ambas_ramas(self):
        self.assertEqual(avisos('int main(){int y; int c=0; if(c) y=1; else y=2; return y;}'), [])

    def test_rama_que_retorna_no_cuenta(self):
        self.assertEqual(avisos('int main(){int y; int c=0; if(c) return 0; else y=2; return y;}'), [])

    def test_asignada_dentro_de_while(self):
        self.assertIn(self.AVISO_Y, avisos('int main(){int y; int c=0; while(c){y=1; c=0;} return y;}'))

    def test_asignada_en_condicion_del_while(self):
        self.assertEqual(avisos('int main(){int y; int c=0; while((y=c) > 0){} return y;}'), [])

    def test_asignada_en_lado_derecho_de_and(self):
        self.assertIn(self.AVISO_Y, avisos('int main(){int y; int c=0; if(c && (y=1)) c=2; return y;}'))

    def test_asignada_en_lado_izquierdo_de_and(self):
        self.assertEqual(avisos('int main(){int y; int c=0; if((y=1) && c) c=2; return y;}'), [])

    def test_uso_antes_de_asignar_en_secuencia(self):
        self.assertIn(self.AVISO_Y, avisos('int main(){int y; int x = y + 1; y = 2; return x;}'))

    def test_un_solo_aviso_por_variable(self):
        self.assertEqual(len(avisos('int main(){int y; int a = y; int b = y; return a+b;}')), 1)

    def test_posfijo_y_compuesta_leen(self):
        self.assertIn("'i' se usa sin haberse inicializado", avisos('int main(){int i; i++; return 0;}'))
        self.assertIn("'i' se usa sin haberse inicializado", avisos('int main(){int i; i += 2; return 0;}'))

    def test_funcion_puede_terminar_sin_return(self):
        self.assertIn("la función 'f' puede terminar sin devolver un valor",
                      avisos('int f(int n){ if(n) return 1; } int main(){return f(1);}'))

    def test_return_en_todas_las_ramas(self):
        self.assertEqual(avisos('int f(int n){ if(n) return 1; else return 2; } int main(){return f(1);}'), [])

    def test_bucle_infinito_no_requiere_return(self):
        self.assertEqual(avisos('int f(){ int i=0; while(1){ i++; if(i>3) return i; } } '
                                'int main(){return f();}'), [])

    def test_void_no_requiere_return(self):
        self.assertEqual(avisos('void f(){ } int main(){ f(); return 0; }'), [])



# ----------------------------------------------------------------------
class TestArreglos(unittest.TestCase):
    def test_lectura_y_escritura(self):
        out, _ = ejecutar(r"""int main(){ int a[5]; int i; int s = 0;
            for (i = 0; i < 5; i++) a[i] = i * i;
            for (i = 0; i < 5; i++) s += a[i];
            printf("%d %d %d\n", a[2], a[4], s); return 0; }""")
        self.assertEqual(out, '4 16 30\n')

    def test_inicializadores(self):
        out, _ = ejecutar(r"""int g[4] = {10, 2 * 10, -30}; int h[3];
            int main(){ int a[] = {1, 2, 3}; int b[4] = {7};
            printf("%d %d %d %d %d | %d %d | %d %d\n", g[0], g[1], g[2], g[3], h[1], a[2], a[0], b[0], b[3]);
            return 0; }""")
        self.assertEqual(out, '10 20 -30 0 0 | 3 1 | 7 0\n')

    def test_arreglo_como_parametro_se_modifica_el_original(self):
        out, _ = ejecutar(r"""void duplicar(int v[], int n) { int i; for (i = 0; i < n; i++) v[i] *= 2; }
            int suma(int v[], int n) { int s = 0; int i; for (i = 0; i < n; i++) s += v[i]; return s; }
            int g[3] = {1, 2, 3};
            int main(){ int a[2] = {5, 6}; duplicar(a, 2); duplicar(g, 3);
            printf("%d %d %d\n", a[0], a[1], suma(g, 3)); return 0; }""")
        self.assertEqual(out, '10 12 12\n')

    def test_posfijo_y_compuesta_en_elementos(self):
        out, _ = ejecutar(r"""int main(){ int a[3] = {5, 5, 5}; int k = 0; int x;
            x = a[k++]++; a[k] += 10; a[2]--;
            printf("%d %d %d %d %d\n", x, a[0], a[1], a[2], k); return 0; }""")
        self.assertEqual(out, '5 6 15 4 1\n')

    def test_arreglo_de_char_trunca(self):
        out, _ = ejecutar(r"""char c[2] = {300, 1}; int main(){ char d[2]; d[0] = 200; d[1] = 'A' + 1;
            printf("%d %d %c\n", c[0], d[0], d[1]); return 0; }""")
        self.assertEqual(out, '44 -56 B\n')

    def test_inicializador_parcial_dentro_de_un_bucle(self):
        out, _ = ejecutar(r"""int main(){ int r; int s = 0;
            for (r = 0; r < 3; r++) { int a[3] = {r}; s += a[0] + a[1] + a[2]; a[1] = 100; }
            printf("%d\n", s); return 0; }""")
        self.assertEqual(out, '3\n')

    def test_recursion_libera_los_arreglos_locales(self):
        out, _ = ejecutar(r"""int prof(int n) { int a[1000]; a[999] = n; if (n == 0) return 0;
            return a[999] + prof(n - 1); }
            int main(){ int i; int t = 0; for (i = 0; i < 50; i++) t += prof(20);
            printf("%d\n", t); return 0; }""")
        self.assertEqual(out, '10500\n')

    def test_indice_fuera_de_rango_en_ejecucion(self):
        for indice in ('3', '-1'):
            with self.subTest(indice=indice):
                r = compilar('int main(){ int a[3]; int i = ' + indice + '; a[i] = 1; return 0; }')
                self.assertTrue(r.error_ejecucion)
                self.assertIn(f'índice {indice} fuera del arreglo (tamaño 3', r.archivos['salida.txt'])

    def test_errores_semanticos(self):
        casos = {
            'int main(){ int b[0]; return 0; }': "el tamaño del arreglo 'b' debe ser una constante positiva",
            'int main(){ int n = 3; int b[n]; return 0; }': 'debe ser una constante positiva',
            'int main(){ int c[2] = {1, 2, 3}; return 0; }': "demasiados valores para 'c': 3 (tamaño 2)",
            'int main(){ int d[]; return 0; }': "falta el tamaño del arreglo 'd'",
            'int main(){ int a[2]; int y = a; return 0; }': "el arreglo 'a' debe usarse con un índice",
            'int main(){ int x = 1; x[1] = 2; return 0; }': "'x' no es un arreglo",
            'int main(){ int a[2]; a = 5; return 0; }': "no se puede asignar al arreglo 'a' completo",
            'int f(int v[]) { return v[0]; } int main(){ int x = 0; return f(x); }':
                "el argumento 1 de 'f' debe ser un arreglo de int",
            'int f(int v[]) { return v[0]; } int main(){ char c[2]; return f(c); }': 'no de char',
            'int f(int v) { return v; } int main(){ int a[2]; return f(a); }': "el arreglo 'a' debe usarse",
            'int main(){ int x = {1}; return 0; }': 'solo los arreglos se inicializan con { ... }',
            'int main(){ int a[2] = 5; return 0; }': "el arreglo 'a' se inicializa con una lista",
            'int n = 1; int g[2] = {n}; int main(){ return 0; }': 'el inicializador global debe ser una constante',
        }
        for src, fragmento in casos.items():
            with self.subTest(src=src):
                self.assertTrue(any(fragmento in m for m in mensajes(src, 'error')), mensajes(src))

    def test_indice_constante_fuera_de_rango_avisa(self):
        self.assertIn("el índice 5 está fuera del arreglo 'a' (tamaño 3)",
                      avisos('int main(){ int a[3]; a[5] = 1; return 0; }'))

    def test_tamano_con_expresion_constante(self):
        self.assertEqual(ejecutar('int main(){ int a[2 * 3 + 1]; a[6] = 4; return a[6]; }')[1], 4)

    def test_globales_con_expresiones_constantes(self):
        self.assertEqual(ejecutar('int g = 3 + 4 * 2; int main(){ return g; }')[1], 11)

    def test_arreglos_no_generan_avisos_de_flujo(self):
        self.assertEqual(avisos('int main(){ int a[3]; return a[0]; }'), [])


# ----------------------------------------------------------------------
class TestScanf(unittest.TestCase):
    def test_suma_hasta_fin_de_entrada(self):
        src = r"""int main(){ int x; int s = 0; int n = 0;
            while (scanf("%d", &x) == 1) { s += x; n++; }
            printf("%d %d %d\n", n, s, scanf("%d", &x)); return 0; }"""
        self.assertEqual(ejecutar(src, '3 4\n  5\n-2')[0], '4 10 -1\n')
        self.assertEqual(ejecutar(src, '')[0], '0 0 -1\n')

    def test_varios_valores_caracteres_y_literales(self):
        src = r"""int main(){ int a; int b; char op; int r;
            r = scanf("%d %c %d", &a, &op, &b);
            printf("%d%c%d r=%d\n", a, op, b, r);
            r = scanf(" (%d,%d)", &a, &b);
            printf("%d %d r=%d\n", a, b, r); return 0; }"""
        self.assertEqual(ejecutar(src, '12 + 30\n(7,8)')[0], '12+30 r=3\n7 8 r=2\n')

    def test_lectura_fallida_conserva_el_valor(self):
        src = r"""int main(){ int a = 99; int r = scanf("%d", &a); printf("%d %d\n", a, r); return 0; }"""
        self.assertEqual(ejecutar(src, 'hola')[0], '99 0\n')

    def test_lectura_en_elementos_de_arreglo(self):
        src = r"""int main(){ int v[3]; int i = 0; int n;
            while (i < 3 && scanf("%d", &v[i]) == 1) i++;
            scanf("%d %d", &n, &v[n]);
            printf("%d %d %d %d\n", v[0], v[1], v[2], n); return 0; }"""
        # en `scanf("%d %d", &n, &v[n])` el índice se toma ANTES de leer n, como en C
        self.assertEqual(ejecutar(src, '1 2 3 2 9')[0], '9 2 3 2\n')

    def test_scanf_en_char_trunca(self):
        src = r"""int main(){ char c; scanf("%d", &c); printf("%d\n", c); return 0; }"""
        self.assertEqual(ejecutar(src, '300')[0], '44\n')

    def test_errores(self):
        casos = {
            'int main(){ int x; scanf("%d", x); return 0; }': 'deben ser direcciones, como &x',
            'int main(){ int x; int y = &x; return 0; }': 'el operador & solo puede usarse',
            'int main(){ int a[2]; scanf("%d", &a); return 0; }': "indica el elemento: &a[i]",
            'int main(){ int x; scanf("%d %d", &x); return 0; }': 'el formato pide 2 valor(es) y se pasaron 1',
            'int main(){ scanf(5); return 0; }': 'scanf requiere una cadena de formato',
        }
        for src, fragmento in casos.items():
            with self.subTest(src=src):
                self.assertTrue(any(fragmento in m for m in mensajes(src, 'error')), mensajes(src))

    def test_scanf_cuenta_como_asignacion(self):
        self.assertEqual(avisos('int main(){ int x; scanf("%d", &x); return x; }'), [])


# ----------------------------------------------------------------------
class TestBreakContinue(unittest.TestCase):
    def test_break_y_continue_en_for(self):
        out, _ = ejecutar(r"""int main(){ int i; int s = 0;
            for (i = 0; i < 10; i++) { if (i % 2 == 0) continue; if (i > 7) break; s += i; }
            printf("%d %d\n", s, i); return 0; }""")
        self.assertEqual(out, '16 9\n')        # continue sí ejecuta el i++

    def test_break_y_continue_en_while(self):
        out, _ = ejecutar(r"""int main(){ int j = 0; int k = 0; int n = 0;
            while (1) { j++; if (j == 5) break; }
            while (k < 10) { k++; if (k % 3) continue; n++; }
            printf("%d %d\n", j, n); return 0; }""")
        self.assertEqual(out, '5 3\n')

    def test_break_solo_sale_del_bucle_interno(self):
        out, _ = ejecutar(r"""int main(){ int i; int j; int c = 0;
            for (i = 0; i < 3; i++) for (j = 0; j < 10; j++) { if (j == 2) break; c++; }
            printf("%d\n", c); return 0; }""")
        self.assertEqual(out, '6\n')

    def test_fuera_de_un_bucle(self):
        msgs = mensajes('int main(){ break; continue; return 0; }', 'error')
        self.assertIn('break solo puede usarse dentro de un bucle', msgs)
        self.assertIn('continue solo puede usarse dentro de un bucle', msgs)

    def test_flujo_con_break(self):
        # el valor asignado antes del break llega a la salida del bucle
        self.assertEqual(avisos('int main(){ int x; while (1) { x = 3; break; } return x; }'), [])
        # un while (1) con break SÍ puede llegar al final de la función
        self.assertIn("la función 'g' puede terminar sin devolver un valor",
                      avisos('int g(){ while (1) { break; } } int main(){ return g(); }'))
        # continue no debe provocar avisos falsos en el paso del for
        self.assertEqual(avisos('int main(){ int i; int s = 0; for (i = 0; i < 3; i++) { if (i) continue; '
                                's++; } return s; }'), [])

# ----------------------------------------------------------------------
class TestOptimizador(unittest.TestCase):
    """El código optimizado debe producir exactamente la misma salida que el sin optimizar."""

    PROGRAMAS = [
        leer_ejemplo('01_fibonacci.c'),
        leer_ejemplo('04_globales_while.c'),
        r'int main(){int i=5; int a=i++; printf("%d %d\n",a,i); return a+i;}',
        r'int main(){int _a; int b=2; _a=b*3; int x=_a; printf("%d\n", x+0*1); return x;}',
        r'int main(){int x=3; x = x*1 + 0; x += 2*3; x -= 0; printf("%d\n", -(-x) + !0); return !x;}',
        r'int g=-4; int h(int a, int b){return a%b - b/a;} '
        r'int main(){int i; int s=0; for(i=1;i<20;i++){ if(i%3==0 || i%5==0) s+=h(i,g); } '
        r'printf("%d\n", s); return s;}',
        r'int main(){int a=1; int b=0; while(a<1000 && !(b>50)){a=a*2; b++;} printf("%d %d\n",a,b); return 0;}',
        r'char f(char c){return c*3;} int main(){char c=100; c++; char d = f(c) + 300; '
        r'printf("%d %d %d\n", c, d, f(90)); return d;}',
        r'int g[5] = {5, 1, 4}; void inc(int v[], int i) { v[i]++; } int main(){ int a[4] = {0}; int i; '
        r'for (i = 0; i < 4; i++) { if (i == 2) continue; a[i] = g[i] * 2 + 0; inc(a, i); } '
        r'int x; int n = 0; while (scanf("%d", &x) == 1) { if (x < 0) break; a[n % 4] += x; n++; } '
        r'printf("%d %d %d %d %d\n", a[0], a[1], a[2], a[3], n); return a[1]; }',
    ]

    def test_equivalencia(self):
        for src in self.PROGRAMAS:
            with self.subTest(src=src[:60]):
                entrada = '4 5 6 -1 9'
                self.assertEqual(ejecutar_pipeline(src, True, entrada), ejecutar_pipeline(src, False, entrada))

    def test_plegado_de_constantes(self):
        r = compilar(r'int main(){int x = 2*3+4; char c = 300; return x+c;}')
        self.assertIn('x = 10', r.archivos['programa.opt.tac'])
        self.assertIn('c = 44', r.archivos['programa.opt.tac'])

    def test_temporales_no_son_identificadores_c(self):
        tac = compilar(leer_ejemplo('01_fibonacci.c')).archivos['programa.tac']
        self.assertNotRegex(tac, r'\b_t\d')
        self.assertRegex(tac, r'\$t\d')


# ----------------------------------------------------------------------
class TestDiagnosticos(unittest.TestCase):
    def test_numeral_en_medio_de_linea_es_error(self):
        self.assertIn("carácter no válido '#'", mensajes('int main(){int x=1; # x=2;\n return x;}'))

    def test_directiva_al_inicio_se_ignora(self):
        self.assertEqual(mensajes('  #include <stdio.h>\nint main(){return 0;}'), [])

    def test_comentario_sin_cerrar(self):
        self.assertIn('comentario /* sin cerrar', mensajes('int main(){ /* hola \n return 0;}'))

    def test_numero_mal_formado(self):
        self.assertIn("número mal formado '123abc'", mensajes('int main(){int x=123abc; return 0;}'))
        self.assertIn("número mal formado '0xZZ'", mensajes('int main(){int x=0xZZ; return 0;}'))

    def test_hexadecimal(self):
        self.assertEqual(ejecutar('int main(){return 0x1F;}')[1], 31)

    def test_global_y_funcion_con_el_mismo_nombre(self):
        self.assertIn("'g' ya está declarado como variable global",
                      mensajes('int g=1; int g(){return 2;} int main(){return 0;}'))
        self.assertIn("'f' ya está declarado como función",
                      mensajes('int f(){return 2;} int f=1; int main(){return 0;}'))

    def test_printf_formato_y_argumentos(self):
        self.assertIn('el formato pide 2 valor(es) y se pasaron 1',
                      mensajes(r'int main(){printf("%d %d\n", 1); return 0;}'))

    def test_falta_main(self):
        self.assertIn("no se encontró la función 'main'", mensajes('int f(){return 1;}'))

    def test_posiciones(self):
        d = compilar('int main(){\n  return zz;\n}').diagnosticos[0]
        self.assertEqual((d.linea, d.columna, d.longitud), (2, 10, 2))


# ----------------------------------------------------------------------
class TestRecuperacionDeErrores(unittest.TestCase):
    """Tras un error, el parser debe seguir analizando sin inventar errores en cascada."""

    def errores(self, src):
        return [(d.linea, d.mensaje) for d in compilar(src).diagnosticos if d.es_error]

    def test_falta_parentesis_antes_de_un_bloque(self):
        src = 'int main() {\n  if (1 {\n    int a = 1;\n  }\n  return 0;\n}\n'
        self.assertEqual(self.errores(src), [(2, "se esperaba ')' pero se encontró '{'")])

    def test_bloques_anidados_dentro_del_bloque_saltado(self):
        src = 'int main() {\n  while (1 {\n    if (1) { int a = 1; }\n  }\n  return 0;\n}\n'
        self.assertEqual(len(self.errores(src)), 1)

    def test_falta_punto_y_coma_no_se_come_la_siguiente_linea(self):
        src = 'int main() {\n  int a = 1\n  int b = 2;\n  return b +;\n}\n'
        self.assertEqual([linea for linea, _ in self.errores(src)], [2, 4])

    def test_varios_errores_independientes(self):
        src = 'int main() {\n  int a = ;\n  a = (1 + ;\n  return a\n}\n'
        self.assertEqual([linea for linea, _ in self.errores(src)], [2, 3, 4])

    def test_basura_en_el_nivel_superior(self):
        src = '} ) int x;\nint main() { return x; }\n'
        r = compilar(src)
        self.assertEqual(r.errores, 2)        # '}' y ')' sueltos; el resto se analiza bien


# ----------------------------------------------------------------------
class TestLimitesYEjecucion(unittest.TestCase):
    def test_demasiadas_variables_locales(self):
        src = 'int main(){' + ''.join(f'int v{i}={i};' for i in range(300)) + 'return v0;}'
        r = compilar(src)
        self.assertTrue(any('máximo 255' in d.mensaje and d.fase == 'código' for d in r.diagnosticos))
        self.assertNotIn('programa.bin', r.archivos)

    def test_limite_de_variables_justo(self):
        src = 'int main(){' + ''.join(f'int v{i}={i};' for i in range(250)) + 'return v249;}'
        self.assertEqual(ejecutar(src)[1], 249)

    def test_codigo_mayor_a_64k(self):
        cuerpo = ''.join(f'x = x + {i % 7 + 1};' for i in range(9000))
        r = compilar('int main(){int x=0; int i=0; while(i<1){' + cuerpo + 'i++;} return x;}')
        self.assertTrue(any('65536' in d.mensaje for d in r.diagnosticos))

    def test_bytes_del_binario_en_rango(self):
        hexdump = compilar(leer_ejemplo('01_fibonacci.c')).archivos['programa.bin']
        for fila in hexdump.splitlines()[1:]:
            for byte in fila.split(':', 1)[1].split('|')[0].split():
                self.assertEqual(len(byte), 2, fila)

    def test_bucle_infinito_se_detiene(self):
        r = compilar('int main(){while(1){} return 0;}')
        self.assertTrue(r.error_ejecucion)
        self.assertIn('límite de pasos', r.archivos['salida.txt'])

    def test_division_entre_cero_en_ejecucion(self):
        r = compilar('int main(){int z=0; return 5/z;}')
        self.assertTrue(r.error_ejecucion)
        self.assertIn('[error en ejecución: división entre cero]', r.archivos['salida.txt'])


# ----------------------------------------------------------------------
class TestRobustez(unittest.TestCase):
    def test_entradas_aleatorias_no_rompen_el_compilador(self):
        rnd = random.Random(1234)
        toks = ['int', 'x', 'main', '(', ')', '{', '}', ';', '=', '1', '+', 'if', 'else', 'while', 'for',
                'return', ',', '"a"', '"%d"', 'void', 'char', '++', '--', '&&', '/', '0', "'c'", '#', '/*', '@',
                'printf', '_t1', 'L1', '12ab', '+=', 'y', '[', ']', '&', 'scanf', 'break', 'continue',
                'a[2]', 'int a[3];', 'a[x]']
        for _ in range(1500):
            src = ' '.join(rnd.choice(toks) for _ in range(rnd.randint(1, 30)))
            try:
                r = compilar(src)
            except Exception as ex:   # pragma: no cover - solo se ejecuta si hay un fallo
                self.fail(f'excepción interna con {src!r}: {ex!r}')
            self.assertNotIn('error interno', r.archivos.get('salida.txt', ''), src)


# ----------------------------------------------------------------------
class TestConsola(unittest.TestCase):
    def correr(self, *args):
        return subprocess.run([sys.executable, os.path.join(RAIZ, 'compilador_c.py'), *args],
                              capture_output=True, text=True, encoding='utf-8', errors='replace')

    def test_compila_y_genera_archivos(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.correr(os.path.join(RAIZ, 'ejemplos', '01_fibonacci.c'), '-o', d)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(len(os.listdir(d)), 9)

    def test_errores_de_compilacion_devuelven_1(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.correr(os.path.join(RAIZ, 'ejemplos', '02_errores_semanticos.c'), '-o', d)
            self.assertEqual(p.returncode, 1)

    def test_error_en_ejecucion_devuelve_1(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'div.c')
            with open(src, 'w', encoding='utf-8') as f:
                f.write('int main(){int z=0; return 1/z;}')
            p = self.correr(src, '-o', os.path.join(d, 'out'))
            self.assertEqual(p.returncode, 1)

    def test_entrada_desde_archivo_y_stdin(self):
        ejemplo = os.path.join(RAIZ, 'ejemplos', '13_ordenamiento_burbuja.c')
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, 'datos.txt')
            with open(ruta, 'w', encoding='utf-8') as f:
                f.write('9 8 7')
            p = self.correr(ejemplo, '-o', d, '--entrada', ruta)
            self.assertIn('3 números ordenados: 7 8 9', p.stdout)
            p = subprocess.run([sys.executable, os.path.join(RAIZ, 'compilador_c.py'), ejemplo, '-o', d, '-e', '-'],
                               input='2 1', capture_output=True, text=True, encoding='utf-8')
            self.assertIn('2 números ordenados: 1 2', p.stdout)

    def test_archivo_inexistente(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.correr(os.path.join(d, 'no_existe.c'), '-o', d)
            self.assertEqual(p.returncode, 2)
            self.assertNotIn('Traceback', p.stderr)


# ----------------------------------------------------------------------
def cerrar_ventana(root):
    """Cancela los temporizadores pendientes (parpadeos, tandas de ejecución) y cierra la ventana.
    Si no, se dispararían durante la prueba siguiente, con la ventana ya destruida."""
    for pendiente in root.tk.splitlist(root.tk.call('after', 'info')):
        root.tk.call('after', 'cancel', pendiente)
    root.destroy()


class TestInterfaz(unittest.TestCase):
    """Pruebas de humo de la interfaz gráfica (se saltan si no hay pantalla o tkinter)."""

    def setUp(self):
        try:
            import tkinter as tk
            from compilador import gui
        except ImportError:
            self.skipTest('tkinter no está instalado')
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no hay pantalla disponible')
        self.root.withdraw()
        self.gui = gui
        self.app = gui.App(self.root)

    def tearDown(self):
        self.app.trabajo += 1          # detiene cualquier ejecución en curso
        cerrar_ventana(self.root)

    def esperar_ejecucion(self, segundos=10):
        import time
        limite = time.time() + segundos
        while 'salida.txt' not in (self.app.resultado.archivos if self.app.resultado else {}):
            if time.time() > limite:
                self.fail('la ejecución no terminó a tiempo')
            self.root.update()
        return self.app.salida.get('1.0', 'end-1c')

    def cargar(self, nombre):
        nombres = [n for n, _, _ in self.app.ejemplos]
        self.app.combo.current(nombres.index(nombre))
        self.app.cargar_ejemplo()

    def test_arranca_con_el_primer_ejemplo_y_lo_ejecuta(self):
        self.assertIn('fib(9) = 34', self.esperar_ejecucion())
        self.assertIn('Compilado y ejecutado', self.app.estado.cget('text'))
        self.assertFalse(self.app.modificado)

    def test_ejemplo_con_scanf_carga_su_entrada(self):
        self.cargar('13_ordenamiento_burbuja.c')
        self.assertEqual(self.app.entrada.get('1.0', 'end-1c').split(), '42 7 19 3 88 1 56 23'.split())
        self.assertIn('1 3 7 19 23 42 56 88', self.esperar_ejecucion())

    def test_errores_en_el_panel_de_problemas(self):
        self.cargar('03_errores_lexicos_sintacticos.c')
        self.root.update()
        self.assertEqual(len(self.app.tabla.get_children()), 3)
        self.assertIn('no se ejecutó', self.app.salida.get('1.0', 'end-1c'))
        self.assertTrue(self.app.editor.tag_ranges('err'))

    def test_la_mascota_reacciona(self):
        self.esperar_ejecucion()
        self.assertEqual(self.app.mascota.estado, 'feliz')
        self.cargar('03_errores_lexicos_sintacticos.c')
        self.assertEqual(self.app.mascota.estado, 'triste')
        self.cargar('17_fuera_de_rango.c')
        self.esperar_ejecucion()
        self.assertEqual(self.app.mascota.estado, 'sorprendido')

    def test_clic_en_la_mascota_da_un_consejo(self):
        self.app.mascota._clic()
        self.assertTrue(self.app.pista.cget('text').startswith('Miau:'))

    def test_bucle_infinito_no_bloquea_y_se_abandona_al_editar(self):
        self.app.editor.delete('1.0', 'end')
        self.app.editor.insert('1.0', 'int main() { while (1) { } return 0; }')
        self.app.compilar()
        # el bucle de eventos real (no update(), que procesaría todas las tandas seguidas)
        self.root.after(300, self.root.quit)
        self.root.mainloop()
        self.assertIn('Ejecutando', self.app.salida.get('1.0', 'end-1c'))
        self.app.editor.delete('1.0', 'end')
        self.app.editor.insert('1.0', 'int main() { printf("ya\\n"); return 0; }')
        self.app.compilar()
        self.assertIn('ya', self.esperar_ejecucion(5))


class TestGatitos(unittest.TestCase):
    """Los dibujos de gatitos (se saltan si no hay pantalla o tkinter)."""

    def setUp(self):
        try:
            import tkinter as tk
            from compilador import gatitos
        except ImportError:
            self.skipTest('tkinter no está instalado')
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no hay pantalla disponible')
        self.root.withdraw()
        self.tk, self.gatitos = tk, gatitos

    def tearDown(self):
        cerrar_ventana(self.root)

    def test_todos_los_pelajes_y_animos_se_dibujan(self):
        c = self.tk.Canvas(self.root, width=200, height=200)
        for pelaje in self.gatitos.PELAJES:
            for animo in self.gatitos.ANIMOS:
                for cuerpo in (False, True):
                    with self.subTest(pelaje=pelaje, animo=animo, cuerpo=cuerpo):
                        c.delete('all')
                        self.gatitos.dibujar_gato(c, 100, 60, 30, pelaje, animo, cuerpo=cuerpo, cola=0.5)
                        self.assertGreater(len(c.find_withtag('gato')), 10)

    def test_icono(self):
        img = self.gatitos.icono_gato(self.root, 32)
        self.assertEqual((img.width(), img.height()), (32, 32))
        self.assertEqual(img.get(16, 20)[:3], (244, 162, 97))       # el centro es pelo naranja
        self.assertTrue(img.transparency_get(0, 31))                # la esquina es transparente

    def test_bienvenida_avanza_y_avisa_al_terminar(self):
        terminada = []
        b = self.gatitos.PantallaBienvenida(self.root, al_terminar=lambda: terminada.append(True))
        b.MS_POR_PASO = 1
        for _ in range(len(b.MENSAJES) + 1):
            b._tick()
        self.assertEqual(terminada, [True])
        self.assertTrue(b.terminado)

    def test_bienvenida_se_salta_con_un_clic(self):
        terminada = []
        b = self.gatitos.PantallaBienvenida(self.root, al_terminar=lambda: terminada.append(True))
        b.terminar()
        b.terminar()                     # un segundo clic no hace nada
        self.assertEqual(terminada, [True])


if __name__ == '__main__':
    unittest.main()
