# KING$ III COMPILER

Un compilador de un subconjunto de C, escrito en Python desde cero, **sin
librerías externas**. Toma un programa `.c`, lo pasa por las mismas fases que un
compilador real y al final lo ejecuta en una máquina virtual propia.

Lo interesante no es solo que compile: **cada fase deja su resultado en un
archivo**, así que se puede ver cómo el código fuente se va transformando, paso
a paso, hasta convertirse en bytes que una máquina ejecuta.

```
programa.c ─▶ tokens ─▶ árbol ─▶ símbolos ─▶ código intermedio ─▶ optimizado ─▶ ensamblador ─▶ bytes ─▶ ¡ejecución!
```

---

## Índice

1. [Cómo usarlo](#cómo-usarlo)
2. [Qué parte de C entiende](#qué-parte-de-c-entiende)
3. [Ejemplos incluidos](#ejemplos-incluidos)
4. [La interfaz gráfica](#la-interfaz-gráfica)
5. [El viaje de un programa: las 8 fases](#el-viaje-de-un-programa-las-8-fases)
6. [Errores y avisos](#errores-y-avisos)
7. [Cómo está organizado el código](#cómo-está-organizado-el-código)
8. [Pruebas](#pruebas)
9. [Cómo lo desarrollamos](#cómo-lo-desarrollamos)
10. [Limitaciones](#limitaciones)
11. [Para saber más](#para-saber-más)

---

## Cómo usarlo

**Requisitos:** Python 3.8 o superior. Nada más. La interfaz gráfica usa
`tkinter`, que ya viene con Python en Windows y macOS (en Linux:
`sudo apt install python3-tk`).

```bash
# Interfaz gráfica: editor, entrada/salida del programa y una pestaña por fase
python compilador_c.py
python compilador_c.py ejemplos/01_fibonacci.c

# Modo consola: compila, ejecuta y guarda los 9 archivos en la carpeta 'salida/'
python compilador_c.py ejemplos/01_fibonacci.c -o salida

# Con datos para scanf: desde un archivo, o desde el teclado / una tubería con '-'
python compilador_c.py ejemplos/13_ordenamiento_burbuja.c -o salida --entrada datos.txt
echo "5 3 9 1" | python compilador_c.py ejemplos/13_ordenamiento_burbuja.c -o salida -e -

# Abrir la interfaz sin la pantalla de bienvenida de los gatitos
python compilador_c.py --sin-bienvenida

# También funciona como módulo
python -m compilador ejemplos/01_fibonacci.c -o salida
```

En modo consola el programa termina con código `0` si todo fue bien, `1` si
hubo errores de compilación o de ejecución, y `2` si no se pudo leer algún
archivo.

---

## Qué parte de C entiende

| Categoría | Soportado |
|---|---|
| Tipos | `int` (32 bits), `char` (8 bits con signo), `void` |
| Variables | locales, globales, con ámbitos anidados y sombreado (`{ int x; { int x; } }`) |
| Arreglos | de una dimensión, de `int` o `char`, locales y globales: `int a[10];`, `int b[] = {1, 2, 3};` |
| Funciones | parámetros (también arreglos: `int v[]`), valor de retorno, recursión, llamadas a funciones definidas más abajo |
| Control de flujo | `if` / `else`, `while`, `for`, `return`, `break`, `continue` |
| Operadores | `+ - * / %`, `< > <= >= == !=`, `&& \|\| !`, `-x`, `= += -= *= /=`, `x++ x--` (también en elementos: `a[i]++`) |
| Literales | decimales (`42`), hexadecimales (`0x2A`), caracteres (`'a'`, `'\n'`) |
| Entrada y salida | `printf` y `scanf` con `%d`, `%c` y `%%` |
| Constantes | expresiones constantes en tamaños de arreglos e inicializadores globales (`int a[2 * 8];`) |
| Otros | comentarios `//` y `/* */`; las líneas `#include ...` se ignoran |

La aritmética se comporta como en C de verdad: los enteros **desbordan** a 32
bits (`2147483647 + 1` da `-2147483648`), la división **trunca hacia cero**
(`-7 / 2` da `-3`, no `-4` como en Python) y un `char` se queda con 8 bits
(`char c = 300;` guarda `44`).

Hay una diferencia a propósito: **cada acceso a un arreglo se comprueba**. En C
real, `a[10]` en un arreglo de 10 elementos lee o escribe memoria ajena en
silencio (uno de los errores más difíciles de encontrar). Aquí el programa se
detiene con un mensaje claro: `índice 10 fuera del arreglo (tamaño 10, índices
válidos 0 a 9)`.

---

## Ejemplos incluidos

En la carpeta `ejemplos/` hay 18 programas, cada uno pensado para mostrar algo
concreto. También aparecen en el menú **Ejemplos** de la interfaz. Los que leen
datos traen al lado un archivo `.entrada` con datos de muestra, que la interfaz
carga sola en el cuadro de entrada.

| Archivo | Qué hace | Qué demuestra |
|---|---|---|
| `01_fibonacci.c` | Los 10 primeros números de Fibonacci | Recursión, `for`, `printf` con varios valores |
| `02_errores_semanticos.c` | — | 5 errores semánticos y 1 aviso a propósito |
| `03_errores_lexicos_sintacticos.c` | — | Errores léxicos y sintácticos, y cómo se recupera el parser |
| `04_globales_while.c` | Cuenta los pares menores que 10 | Variables globales, `while`, `&&` |
| `05_primos.c` | Primos menores que 50 | Funciones que devuelven 0/1, `return` dentro de un bucle |
| `06_hanoi.c` | Torres de Hanói con 3 discos | Recursión doble, función `void`, parámetros `char` y `%c` |
| `07_mcd_mcm.c` | MCD y MCM con el algoritmo de Euclides | Recursión, funciones que llaman a otras |
| `08_piramide.c` | Dibuja una pirámide de `*` | Bucles anidados, dibujar con caracteres |
| `09_collatz.c` | Conjetura de Collatz del 1 al 30 | `while` con `if`/`else`, modificar un parámetro |
| `10_aritmetica_de_c.c` | — | Desbordamiento de `int` y `char`, división truncada |
| `11_avisos_de_flujo.c` | — | Los dos avisos del análisis de flujo (compila con avisos) |
| `12_error_en_ejecucion.c` | — | Un error que solo aparece al ejecutar (división entre 0) |
| `13_ordenamiento_burbuja.c` | Lee números y los ordena | Arreglos, pasar un arreglo a una función, `scanf` hasta el fin de la entrada, `break` |
| `14_busqueda_binaria.c` | Busca números en una tabla ordenada | Arreglo global con inicializador, `while` con `break` |
| `15_criba.c` | Criba de Eratóstenes hasta 100 | Arreglo de `char` como tabla de sí/no, `continue` |
| `16_adivina_el_numero.c` | Juego de adivinar un número | `scanf` en un `while (1)`, `else if`, `break` |
| `17_fuera_de_rango.c` | — | El clásico `<=` en vez de `<`: la máquina virtual detecta el acceso fuera del arreglo |
| `18_gatitos.c` | Dibuja una fila de gatitos con caracteres | Arreglos de `char` con `%c`, funciones `void`, barras invertidas en cadenas (`"\\"`) |

Por ejemplo, `08_piramide.c` produce:

```
    *
   ***
  *****
 *******
*********
```

---

## La interfaz gráfica

```
┌─ Nuevo · Abrir · Guardar │ Ejemplos ▾ │ ▶ Ejecutar (F5) · Exportar fases ──────── Letra: A− A+ ─┐
│ Código fuente                      │ ▶ Ejecución │ 1 Tokens │ 2 Árbol │ … │ 7 Binario │ Registro │
│  1 int main() {                    │  Entrada  (lo que leerá scanf)                              │
│  2   int x;                        │  ┌───────────────────────────────────────────────────────┐  │
│  3   scanf("%d", &x);              │  │ 42                                                    │  │
│  …                                 │  └───────────────────────────────────────────────────────┘  │
├────────────────────────────────────┤  Salida                                                     │
│ Problemas                          │  ┌───────────────────────────────────────────────────────┐  │
│ ✓ Sin errores ni avisos            │  │ el doble es 84                                        │  │
│                                    │  │ [proceso terminado con código 0]                      │  │
├────────────────────────────────────┴──┴───────────────────────────────────────────────────────┴──┤
│ ✓ Compilado y ejecutado en 3 ms                                                  Ln 3, Col 9   │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Se recompila sola** un momento después de dejar de escribir (o con **F5**),
  también al cambiar la entrada.
- **Ejecución:** arriba se escriben los datos que leerá `scanf` y abajo aparece
  lo que imprime el programa, como en una terminal.
- **Una pestaña por fase**, cada una con una frase que explica qué se está
  viendo: tokens, árbol, símbolos, código intermedio, optimizado, ensamblador y
  binario.
- **Problemas:** los errores y avisos se subrayan en el editor. Al hacer clic en
  uno, el cursor salta a esa posición, y con el cursor encima de un subrayado la
  barra de abajo muestra el mensaje.
- **Nunca se congela:** el programa se ejecuta por tandas de unas 40 000
  instrucciones y entre tanda y tanda la ventana atiende al usuario. Un bucle
  infinito no bloquea nada, y al editar el código la ejecución anterior se
  abandona sola.
- **Para exponer:** con **A− / A+**, **Ctrl + rueda del ratón** o **Ctrl + / Ctrl −**
  se cambia el tamaño de la letra (útil con un proyector).
- **Comodidades del editor:** sangría automática al pulsar Enter (y un nivel más
  después de `{`), la `}` se acomoda sola, se resalta la línea actual y se avisa
  antes de cerrar o abrir otro archivo si hay cambios sin guardar.

Atajos: **F5** ejecutar · **Ctrl+N** nuevo · **Ctrl+O** abrir · **Ctrl+S** guardar.

### Gatitos

El compilador tiene mascota. Todos los gatitos están dibujados con figuras del
`Canvas` de tkinter (óvalos, polígonos, arcos y líneas), sin ninguna imagen
externa, en `compilador/gatitos.py`:

- **Pantalla de bienvenida:** tres gatitos sentados (gris, naranja y negro)
  parpadean y mueven la cola mientras aparecen mensajes como *"Afilando las
  garras del analizador léxico…"* y una fila de huellitas hace de barra de
  progreso. Dura unos 2 segundos; un clic la salta y `--sin-bienvenida` la
  desactiva.
- **La mascota de la barra de estado** reacciona a lo que pasa: está **feliz**
  si el programa compila y se ejecuta bien, **triste** si hay errores,
  **sorprendida** si el programa falla al ejecutarse y **pensativa** mientras
  corre algo largo. Parpadea de vez en cuando y, si le haces clic, te da un
  consejo de uso.
- **El ícono de la ventana** es una carita de gato pintada píxel a píxel.
- Cuando el programa no se puede ejecutar, en la consola aparece un gatito
  dormido, y el panel de problemas vacío dice `Sin errores ni avisos =^.^=`.

---

## El viaje de un programa: las 8 fases

Vamos a seguir a este programa de principio a fin. Todo lo que se muestra
abajo es la salida **real** del compilador.

```c
int main() {
  int limite = 2 * 3;
  int i = 0;
  while (i < limite) i++;
  printf("i = %d\n", i);
  return 0;
}
```

```mermaid
flowchart LR
    A[Código fuente] --> L[1 · Léxico]
    L -- tokens --> S[2 · Sintáctico]
    S -- AST --> M[3 · Semántico]
    M -- AST anotado --> I[4 · Código intermedio]
    I -- TAC --> O[5 · Optimización]
    O -- TAC optimizado --> E[6 · Ensamblador]
    E -- instrucciones de pila --> B[7 · Código máquina]
    B -- bytes --> V[8 · Máquina virtual]
    V --> R[Salida del programa]
```

Las fases 1 a 3 forman el **frontend** (entender el programa y detectar
errores) y las fases 4 a 8 el **backend** (traducirlo y ejecutarlo). Si el
frontend encuentra errores, el backend no se ejecuta: no tiene sentido traducir
un programa que está mal.

---

### Fase 1 · Análisis léxico — de letras a palabras

📄 `compilador/lexico.py` → genera `tokens.lex`

Para la computadora, el código fuente es solo una larga fila de caracteres:
`i`, `n`, `t`, espacio, `m`, `a`... El analizador léxico la recorre y la agrupa
en **tokens**, las "palabras" del lenguaje: palabras reservadas, identificadores,
números, operadores y signos de puntuación. De paso descarta lo que no importa,
como espacios y comentarios.

```
2:3     RESERVADA  int
2:7     ID         limite
2:14    OPERADOR   =
2:16    NUMERO     2
2:18    OPERADOR   *
2:20    NUMERO     3
2:21    OPERADOR   ;
```

Cada token guarda su línea y su columna. Gracias a eso, cualquier error de
cualquier fase posterior puede decir exactamente dónde está.

**La teoría.** Cada tipo de token se describe con una **expresión regular**
(un identificador es `[A-Za-z_]\w*`, un número es `0[xX][0-9a-fA-F]+|\d+`).
En teoría de lenguajes, las expresiones regulares equivalen a **autómatas
finitos**: máquinas muy simples que leen carácter por carácter y deciden si lo
que llevan leído forma un token válido.

Se aplica la regla del **match más largo**: ante `<=` se reconoce un solo
operador `<=` y no `<` seguido de `=`. Por eso los operadores de dos caracteres
se prueban antes que los de uno.

**Errores que detecta:** caracteres que no pertenecen al lenguaje (`@`),
cadenas o comentarios sin cerrar y números mal formados (`123abc`).

---

### Fase 2 · Análisis sintáctico — de palabras a frases

📄 `compilador/sintactico.py` → genera `ast.json`

Ahora toca comprobar que los tokens estén en un orden que tenga sentido, como
cuando revisas que una oración tenga sujeto y verbo. `int = 5 x;` tiene tokens
válidos pero está mal "redactado".

El resultado es un **árbol de sintaxis abstracta (AST)**: una estructura que
representa *qué significa* el programa, sin los detalles de escritura como
paréntesis o punto y coma. Así se ve nuestro `while`:

```
Mientras
├── cond: Binaria (<)
│   ├── Variable i
│   └── Variable limite
└── cuerpo: SentenciaExpr
    └── Posfijo (++)
        └── Variable i
```

**La teoría.** Las reglas del lenguaje forman una **gramática libre de
contexto**. Por ejemplo:

```
sentencia → 'while' '(' expresion ')' sentencia
          | 'return' expresion ';'
          | ...
```

Usamos un **parser de descenso recursivo**: cada regla de la gramática es una
función de Python (`sentencia()`, `expresion()`, `bloque()`...). Cuando una
regla contiene a otra, la función llama a la otra función. Es la técnica más
directa de programar a mano y el código queda casi igual que la gramática.

**La precedencia** (que `2 + 3 * 4` sea `2 + (3 * 4)`) se resuelve con niveles.
Cada nivel solo sabe de sus operadores y le delega el resto al nivel de más
precedencia:

```
||  →  &&  →  == !=  →  < > <= >=  →  + -  →  * / %  →  unarios  →  primarios
(menor precedencia)                                        (mayor precedencia)
```

**Recuperación de errores.** Un compilador que se detiene en el primer error es
desesperante. Cuando el nuestro encuentra uno, usa el **modo pánico**: descarta
tokens hasta un **punto de sincronización**, un lugar desde donde es seguro
seguir analizando:

- justo después de un `;`;
- justo antes de una `}` o de una palabra que inicia otra sentencia (`int`,
  `if`, `while`, `for`, `return`);
- después de un bloque `{ ... }` completo.

El último punto es más importante de lo que parece. En
`while (a < 10 { a++; }` falta un `)`. Si el parser saltara solo hasta el `;`
de `a++;`, confundiría la `}` del `while` con el cierre de `main` y todo lo que
sigue se vería como basura, generando errores falsos "en cascada". Saltar el
bloque entero lo evita, y así se reporta **un error por cada error real**.

---

### Fase 3 · Análisis semántico — ¿tiene sentido lo que dice?

📄 `compilador/semantico.py` → genera `simbolos.sym`

Una frase puede estar bien construida y aun así no tener sentido ("el número
verde duerme"). Lo mismo pasa con el código: `x = y + 1;` es sintácticamente
correcto, pero si `y` nunca se declaró, el programa está mal. Esta fase revisa
el **significado**.

```
ÁMBITO     NOMBRE      TIPO       CLASE    LÍN
main       limite      int        local    2
main       i           int        local    3
```

**Tabla de símbolos y ámbitos.** Cada vez que se abre un bloque `{ }` se apila
un nuevo ámbito, y al cerrarlo se desapila. Para encontrar a qué variable se
refiere un nombre, se busca desde el ámbito más interno hacia afuera. Por eso
una variable interna puede "tapar" a una externa con el mismo nombre. A cada
variable se le da además un nombre único en todo el programa (`x`, `x.1`,
`x.2`...), para que las fases siguientes no se confundan entre las distintas
`x`.

**Comprobaciones:** variables y funciones no declaradas, redeclaraciones,
número de argumentos, uso del resultado de una función `void`, `return` con o
sin valor según el tipo de la función, que el formato de `printf` y `scanf` pida
tantos valores como se le pasan, división entre la constante cero, `break` o
`continue` fuera de un bucle y que exista `main`.

Con los arreglos, además: que el tamaño sea una constante positiva, que no se
den más valores iniciales que elementos, que un arreglo se use siempre con
índice (`a[i]`) salvo al pasarlo a una función que espera `int v[]`, que no se
asigne un arreglo completo (`a = b`) y que `scanf` reciba direcciones (`&x`,
`&a[i]`). Si el índice es una constante fuera de rango (`a[5]` con `int a[3]`),
avisa ya en la compilación.

**Análisis de flujo: ¿esta variable tiene valor?** Es la parte más
interesante de esta fase. El compilador avisa si una variable se puede leer
**por algún camino** antes de que se le asigne valor:

```c
int x;
if (c) x = 5;
return x;      // ⚠ 'x' se usa sin haberse inicializado (si c es 0, x no tiene valor)
```

Funciona así: mientras recorre el programa, el compilador lleva el **conjunto
de variables que seguro tienen valor**.

- Una asignación añade la variable al conjunto.
- En un `if` / `else`, al juntarse los dos caminos, solo sigue segura una
  variable que lo sea en **ambos**: se hace la **intersección** de los
  conjuntos.
- Un `while` puede no ejecutarse ni una vez, así que lo que se asigna dentro no
  cuenta para después del bucle.
- En `a && b`, `b` puede no evaluarse nunca (cortocircuito), así que tampoco
  cuenta lo que se asigna ahí.
- Después de un `return`, `break` o `continue` el código es inalcanzable, y ahí
  no se avisa nada.
- Al salir de un bucle se juntan todos los caminos que llegan ahí: el de la
  condición falsa y el de cada `break`.

Con la misma idea se detecta si una función que debería devolver un valor
**puede llegar al final sin un `return`**. En teoría de compiladores esto es un
**análisis de flujo de datos**; este en concreto se llama de *asignación
definitiva* y es el mismo que usa Java.

---

### Fase 4 · Código intermedio — un idioma neutral

📄 `compilador/intermedio.py` → genera `programa.tac`

Traducir directamente de C a código máquina sería complicado y difícil de
optimizar. Por eso se pasa antes por un lenguaje intermedio, muy simple: el
**código de tres direcciones (TAC)**. Cada instrucción hace **una sola
operación** con, como mucho, tres operandos: `destino = a op b`.

```
func main():
  $t1 = 2 * 3
  limite = $t1
  i = 0
.L1:
  $t2 = i < limite
  ifFalse $t2 goto .L2
  $t3 = i + 1
  i = $t3
  goto .L1
.L2:
  param i
  printf "i = %d\n", 1
  return 0
  return 0
```

Aquí ya se ve cómo desaparecen las estructuras de alto nivel:

- Las **expresiones anidadas** se descomponen en pasos, guardando los
  resultados parciales en **temporales** (`$t1`, `$t2`...).
- Los **bucles e ifs** se convierten en **etiquetas** (`.L1`) y **saltos**
  (`goto`, `ifFalse ... goto`). El `while` de arriba es "evalúa la condición;
  si es falsa salta al final; ejecuta el cuerpo; vuelve arriba".
- `a && b` también se convierte en saltos, y así se respeta el
  **cortocircuito**: si `a` es falso, `b` ni se evalúa.
- `x++` guarda primero el valor anterior en un temporal, porque esa expresión
  vale lo que valía `x` **antes** de incrementarse.
- `break` es un salto al final del bucle; `continue` salta a la condición (en un
  `while`) o al paso (en un `for`, para que el `i++` sí se ejecute).
- Los arreglos usan tres instrucciones propias: `a = alloc 10` reserva el
  arreglo, `t = a[i]` lee un elemento y `a[i] = t` lo escribe.
- `scanf` recibe el valor actual de cada variable y devuelve los leídos en
  temporales: si la lectura falla, la variable conserva su valor, como en C.
- El segundo `return 0` lo añade el compilador al final de toda función, por si
  la ejecución llegara hasta ahí.

**Detalle de diseño.** Los temporales empiezan con `$` y las etiquetas con
`.`, dos caracteres que no pueden aparecer en un nombre de C. Así es imposible
que choquen con una variable del usuario que se llame, por ejemplo, `_t1` o
`L1` (ver [Cómo lo desarrollamos](#cómo-lo-desarrollamos)).

---

### Fase 5 · Optimización — hacer menos trabajo

📄 `compilador/intermedio.py` → genera `programa.opt.tac`

El mismo programa, optimizado:

```
func main():
  limite = 6           ← antes: $t1 = 2 * 3 ; limite = $t1
  i = 0
.L1:
  $t1 = i < limite
  ifFalse $t1 goto .L2
  i = i + 1            ← antes: $t3 = i + 1 ; i = $t3
  goto .L1
...
```

Hay tres optimizaciones:

| Optimización | Qué hace | Ejemplo |
|---|---|---|
| **Plegado de constantes** | Calcula en tiempo de compilación lo que ya se puede saber | `2 * 3` → `6` |
| **Identidades algebraicas** | Elimina operaciones que no cambian nada | `x + 0` → `x`, `x * 1` → `x` |
| **Eliminación de copias** | Si un temporal solo se calcula para copiarse a una variable, se escribe directamente en ella | `$t3 = i + 1; i = $t3` → `i = i + 1` |

La regla de oro de toda optimización: **nunca puede cambiar lo que hace el
programa**. Por eso las pruebas ejecutan cada programa con y sin optimizar y
comprueban que el resultado sea idéntico. Y el plegado usa exactamente las
mismas funciones aritméticas que la máquina virtual
(`compilador/comun.py`), así que `2147483647 + 1` da el mismo resultado se
calcule en tiempo de compilación o de ejecución.

---

### Fase 6 · Ensamblador — instrucciones para una máquina de pila

📄 `compilador/ensamblador.py` → genera `programa.asm`

Nuestra máquina destino no tiene registros: es una **máquina de pila**, igual
que la JVM de Java, WebAssembly o una calculadora RPN. Todas las operaciones
toman sus operandos de la cima de una pila y dejan ahí el resultado. Para
calcular `i + 1`:

```
LOAD 1      pila: [i]          ← apila el valor de la variable en la ranura 1 (i)
PUSH 1      pila: [i, 1]       ← apila la constante 1
ADD         pila: [i+1]        ← saca dos valores y apila su suma
STORE 1     pila: []           ← saca el resultado y lo guarda en i
```

El programa completo:

```
  0000  CALL   main, 0         ← el arranque: llama a main...
  0004  HALT                   ← ...y al volver, se detiene
main:
  0005  ENTER  3               ← reserva 3 ranuras: limite, i, $t1
  0007  PUSH   6
  000C  STORE  0               ← limite = 6
  ...
.L1:
  0015  LOAD   1
  0017  LOAD   0
  0019  LT                     ← i < limite
  ...
  001E  JZ     .L2             ← si es 0 (falso), salta a .L2
```

Cada variable local, parámetro y temporal de una función recibe una **ranura**
numerada. Las globales viven en una zona aparte (`GLOAD` / `GSTORE`).

Los arreglos viven en una tercera zona, la **memoria**. `ALLOC n` reserva un
arreglo y apila su dirección; esa dirección es lo que guarda la variable del
arreglo y lo que se pasa a una función que recibe `int v[]`, así que la función
trabaja sobre el **mismo** arreglo (como en C). `LOADI` y `STOREI` leen y
escriben `dirección[índice]`.

**Dos pasadas.** Cuando el ensamblador llega a `JZ .L2`, todavía no sabe en qué
dirección estará `.L2`, porque está más abajo. Por eso trabaja en dos pasadas:
en la primera calcula la dirección de cada instrucción y de cada etiqueta, y en
la segunda ya puede escribir los saltos con su dirección real.

---

### Fase 7 · Código máquina — bytes de verdad

📄 `compilador/ensamblador.py` → genera `programa.bin`

Cada instrucción se codifica como **1 byte de código de operación** seguido de
sus operandos:

```
0000: 15 05 00 00 00 18 03 01 06 00 00 00 03 00 01 00  |................|
```

Leyendo esos primeros bytes uno por uno:

| Bytes | Instrucción | Significado |
|---|---|---|
| `15` `05 00` `00` | `CALL main, 0` | opcode 0x15, salta a la dirección 0x0005, con 0 argumentos |
| `00` | `HALT` | detener la máquina |
| `18` `03` | `ENTER 3` | reservar 3 ranuras |
| `01` `06 00 00 00` | `PUSH 6` | apilar la constante 6 (4 bytes) |
| `03` `00` | `STORE 0` | guardar en la ranura 0 (`limite`) |

| Tipo de operando | Tamaño | Se usa para |
|---|---|---|
| `u8` | 1 byte | número de ranura, número de argumentos |
| `u16` | 2 bytes | dirección de salto |
| `i32` | 4 bytes | constantes enteras |

Los números de varios bytes van en **little-endian** (el byte menos
significativo primero), como en los procesadores x86 y ARM: la dirección
`0x0005` se escribe `05 00`.

El formato impone límites (máximo 255 variables por función, 64 KB de código...).
Si un programa los supera, el compilador lo reporta como error en vez de
generar bytes inválidos.

---

### Fase 8 · Máquina virtual — ¡a ejecutar!

📄 `compilador/maquina.py` → genera `salida.txt`

```
i = 6

[proceso terminado con código 0]
```

La máquina virtual es un procesador simulado que repite, una y otra vez, el
ciclo básico de cualquier CPU: **buscar → decodificar → ejecutar**. Lee el
byte en la posición `pc` (contador de programa), averigua qué instrucción es,
lee sus operandos y la ejecuta.

- **Pila de operandos:** donde ocurren todos los cálculos.
- **Marcos de llamada:** en cada `CALL` se guarda la dirección de retorno y las
  variables locales de quien llama; `RET` las recupera. Por eso la recursión
  funciona sin más.
- **Memoria de arreglos:** cada arreglo ocupa `n + 1` celdas: primero su tamaño y
  luego sus elementos. Guardar el tamaño junto al arreglo es lo que permite
  comprobar cada índice. Los arreglos locales de una función se liberan al
  volver de ella (`RET`), igual que en la pila de un programa en C.
- **Entrada:** `scanf` lee del texto de entrada que se le da al programa (el
  cuadro **Entrada** de la interfaz o `--entrada` en la consola), con las mismas
  reglas que en C: `%d` se salta los espacios y `%c` lee cualquier carácter.
  `scanf` devuelve cuántos valores leyó, o `-1` (EOF) si la entrada se acabó
  antes de leer el primero.
- **Protección:** si el programa ejecuta más de 10 millones de instrucciones, la
  VM lo detiene (probablemente es un bucle infinito). Una división entre cero o
  un índice fuera del arreglo también detienen el programa con un error de
  ejecución.
- **Velocidad:** unos 3 millones de instrucciones por segundo. El bucle principal
  compara números en vez de nombres de instrucción y pone primero las
  instrucciones más frecuentes (`LOAD`, `STORE`, `PUSH`...).

---

## Errores y avisos

Cada fase reporta sus problemas con la fase, la línea, la columna y un mensaje
en español:

```
[léxico]     ERROR línea 3:17  carácter no válido '@'
[sintáctico] ERROR línea 2:11  se esperaba ';' pero se encontró 'int'
[semántico]  ERROR línea 6:3   variable 'z' no declarada
[semántico]  AVISO línea 10:10  'y' se usa sin haberse inicializado
```

- Un **error** impide generar el programa.
- Un **aviso** señala algo sospechoso, pero el programa se compila y se ejecuta
  igual.

Los ejemplos `02`, `03`, `11` y `12` tienen errores y avisos a propósito para
verlo en acción.

---

## Cómo está organizado el código

```
compilador-c/
├── compilador_c.py          punto de entrada (python compilador_c.py ...)
├── compilador/
│   ├── lexico.py            fase 1
│   ├── sintactico.py        fase 2
│   ├── semantico.py         fase 3 (incluye el análisis de flujo)
│   ├── intermedio.py        fases 4 y 5
│   ├── ensamblador.py       fases 6 y 7
│   ├── maquina.py           fase 8
│   ├── arbol.py             los nodos del AST (Binaria, Si, Mientras, ...)
│   ├── comun.py             tokens, diagnósticos y aritmética de C
│   ├── pipeline.py          compilar(): encadena todas las fases
│   ├── gui.py               interfaz gráfica (tkinter)
│   ├── gatitos.py           la mascota: bienvenida, gatito de la barra de estado e ícono
│   └── cli.py               modo consola
├── ejemplos/                programas de ejemplo (también aparecen en la interfaz)
└── tests/                   pruebas automáticas
```

Un módulo por fase, y cada fase solo depende de la anterior: el léxico produce
tokens, el sintáctico los consume y produce el AST, y así sucesivamente. Para
entender una fase basta con leer su archivo.

Para usar el compilador desde Python:

```python
from compilador import compilar

r = compilar('int main() { printf("hola\\n"); return 0; }')
print(r.archivos['salida.txt'])     # salida de la ejecución
print(r.errores, r.avisos)          # contadores
for d in r.diagnosticos:            # cada error / aviso con su posición
    print(d.linea, d.columna, d.mensaje)
```

---

## Pruebas

```bash
python -m unittest discover -s tests -v
```

106 pruebas, sin dependencias externas (también funcionan con `pytest`):

| Grupo | Qué comprueba |
|---|---|
| Ejemplos | La salida exacta y los diagnósticos de los 18 programas de `ejemplos/`, con su entrada |
| Arreglos | Lectura y escritura, inicializadores, paso a funciones, `char`, índices fuera de rango, errores |
| `scanf` | Lectura hasta el fin de la entrada, varios valores, literales, lecturas fallidas, errores |
| `break` / `continue` | En `for` y `while`, bucles anidados y su efecto en el análisis de flujo |
| Recuperación de errores | Que cada error se reporte una sola vez, sin errores en cascada |
| Semántica de C | `x++`, desbordamiento, división truncada, cortocircuito, sombreado, `printf` |
| `char` | Truncamiento a 8 bits en asignaciones, parámetros, retornos y globales |
| Flujo | Los avisos de variable no inicializada y de función sin `return` |
| Optimizador | Que el código optimizado y el sin optimizar den la misma salida |
| Diagnósticos | Que cada error se detecte, con el mensaje y la posición correctos |
| Límites | Que un programa que no cabe en el formato dé error en lugar de bytes inválidos |
| Robustez | 1500 programas aleatorios sin que el compilador falle internamente |
| Consola | Los códigos de salida del modo consola y la opción `--entrada` |
| Interfaz | Que arranque, cargue ejemplos con su entrada, muestre errores, que la mascota reaccione y que no se bloquee con un bucle infinito (se salta si no hay pantalla) |
| Gatitos | Que todos los pelajes y ánimos se dibujen, el ícono y que la bienvenida avance, termine y se pueda saltar |

---

## Cómo lo desarrollamos

1. **Primera versión.** Empezamos con todo el compilador en un solo archivo:
   así era rápido de escribir y cada fase se probaba a mano con los ejemplos.
   Funcionaba con los programas de prueba, pero el archivo creció hasta casi
   1400 líneas, con nombres de una letra y sin pruebas automáticas.

2. **Auditoría.** Revisamos el código como lo haría un equipo de ingeniería de
   software y lo atacamos con programas pensados para romperlo. Aparecieron
   errores que los ejemplos nunca habían mostrado. Los más graves generaban
   **código incorrecto sin ningún aviso**:
   - `a = i++` guardaba en `a` el valor *nuevo* de `i`.
   - Una variable del usuario llamada `_t1` chocaba con el temporal interno
     `_t1`, y una función llamada `L1` con la etiqueta `L1`.
   - Un programa demasiado grande generaba saltos a direcciones equivocadas.

3. **Corrección con pruebas.** Por cada error escribimos una prueba que lo
   reproduce y comprobamos que fallaba con el código original y pasaba con el
   corregido. Así cada prueba demuestra que el error existía y evita que vuelva.

4. **Refactorización.** Con las pruebas como red de seguridad, separamos el
   archivo en un módulo por fase, convertimos el AST de diccionarios a clases
   y renombramos todo con nombres descriptivos. Las pruebas detectaron un error
   que introdujimos al hacerlo (el parser se quedaba en un bucle infinito con
   una `}` sobrante). Al terminar comprobamos que los ejemplos producían
   exactamente la misma salida que antes.

5. **Mejoras del análisis.** Sustituimos el aviso de "variable no
   inicializada", que era muy ingenuo, por un análisis de flujo real, y
   añadimos el truncamiento de `char` a 8 bits.

6. **Mejor recuperación de errores.** Al escribir este README notamos que el
   ejemplo 03 mostraba 5 errores cuando en realidad tiene 3: los otros 2 eran
   errores falsos en cascada. Ajustamos los puntos de sincronización del parser
   y añadimos 8 ejemplos nuevos que demuestran cada característica.

7. **Arreglos, `scanf` y `break` / `continue`.** Con esto ya caben programas
   tipo tarea: ordenar, buscar, cribar, juegos que leen datos. Los arreglos
   tocaron todas las fases: el parser (`a[i]`, `{1, 2, 3}`, `int v[]`), el
   semántico (tamaños, índices, paso a funciones), el código intermedio
   (`alloc`, lecturas y escrituras indexadas) y la máquina virtual, que ganó una
   memoria con comprobación de índices. De paso la hicimos 4 veces más rápida.

8. **Una interfaz más amena.** La revisamos con capturas de pantalla reales y
   encontramos que lo más importante, lo que imprime el programa, estaba
   escondido entre 9 archivos, que el panel de errores casi no se veía con el
   escalado de pantalla de Windows y que un bucle infinito congelaba la ventana.
   La rediseñamos alrededor de una pestaña de **Ejecución** con entrada y
   salida, y medimos la respuesta: con un bucle infinito corriendo, la ventana
   pasó de responder cada ~200 ms a cada ~15 ms. Primero lo intentamos con un
   hilo aparte, pero el GIL de Python hacía que la ventana y el programa se
   pelearan; ejecutar por tandas resultó más simple y mucho más fluido.

9. **Gatitos.** Le dimos personalidad: una pantalla de bienvenida, una mascota
   que reacciona al resultado de cada compilación y un ícono propio, todo
   dibujado con figuras del `Canvas`. Además de bonita, la mascota sirve: su
   cara dice de un vistazo si el programa compiló, y al hacerle clic enseña los
   atajos y trucos de la interfaz.

**Lo que aprendimos:** que un compilador "funcione con los ejemplos" dice muy
poco. Los errores interesantes estaban en los casos raros, y solo los
encontramos cuando buscamos activamente romperlo.

---

## Limitaciones

Es un compilador didáctico, así que deja fuera bastante de C:

- No hay punteros, `struct`, `float`, `do-while` ni `switch`.
- Los arreglos son de una sola dimensión (no hay matrices `int m[3][3]`) y no
  hay cadenas como valores: no se puede guardar `"hola"` en un arreglo de `char`
  ni imprimir con `%s`.
- No hay prototipos (`int f(int);`) ni preincremento (`++i`).
- `printf` y `scanf` solo admiten `%d`, `%c` y `%%`.
- Un programa es un solo archivo; no hay biblioteca estándar más allá de
  `printf` y `scanf`.
- El análisis de variables no inicializadas es **conservador**: si una variable
  solo se asigna dentro de un bucle, avisa al usarla después aunque el bucle
  siempre se ejecute. Tampoco revisa los elementos de los arreglos.

---

## Para saber más

- Aho, Lam, Sethi y Ullman, *Compiladores: principios, técnicas y herramientas*
  (el "libro del dragón"). Es la referencia clásica para todas las fases.
- Robert Nystrom, *Crafting Interpreters* (gratuito en línea). Explica de forma
  muy amena el descenso recursivo y las máquinas virtuales de pila.
