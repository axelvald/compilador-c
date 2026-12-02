// Ordenamiento burbuja: lee números hasta que se acaba la entrada, los ordena y los imprime.
// Demuestra: arreglos, pasar un arreglo a una función (la función modifica el
// original), scanf dentro de un while y break.
// Entrada de ejemplo: la del archivo 13_ordenamiento_burbuja.entrada
void ordenar(int v[], int n) {
  int i;
  int j;
  for (i = 0; i < n - 1; i++) {
    for (j = 0; j < n - 1 - i; j++) {
      if (v[j] > v[j + 1]) {
        int tmp = v[j];
        v[j] = v[j + 1];
        v[j + 1] = tmp;
      }
    }
  }
}

int main() {
  int datos[100];
  int n = 0;
  int x;
  while (scanf("%d", &x) == 1) {
    if (n == 100) {
      printf("solo caben 100 números; el resto se ignora\n");
      break;
    }
    datos[n] = x;
    n++;
  }
  ordenar(datos, n);
  int i;
  printf("%d números ordenados:", n);
  for (i = 0; i < n; i++) printf(" %d", datos[i]);
  printf("\n");
  return 0;
}
