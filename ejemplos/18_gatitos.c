// Una fila de gatitos dibujados con caracteres, cada uno con su propia carita.
// Demuestra: arreglos de char impresos con %c, funciones void, bucles y
// cómo se escribe una barra invertida en una cadena ("\\").
// Entrada: cuántos gatitos dibujar (1 a 6). Ver 18_gatitos.entrada
char ojos[6] = {'o', '^', '-', '*', 'O', 'u'};
char boca[6] = {'w', 'v', 'w', 'o', 'w', '3'};

void orejas(int n) {
  int i;
  for (i = 0; i < n; i++) printf(" /\\_/\\   ");
  printf("\n");
}

void caras(int n) {
  int i;
  for (i = 0; i < n; i++) printf("( %c.%c )  ", ojos[i], ojos[i]);
  printf("\n");
}

void bigotes(int n) {
  int i;
  for (i = 0; i < n; i++) printf(" > %c <   ", boca[i]);
  printf("\n");
}

int main() {
  int n;
  if (scanf("%d", &n) != 1 || n < 1) n = 3;
  if (n > 6) n = 6;
  orejas(n);
  caras(n);
  bigotes(n);
  printf("\n%d gatitos listos para compilar. Miau.\n", n);
  return 0;
}
