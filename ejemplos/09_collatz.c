// Conjetura de Collatz: si n es par se divide entre 2, si es impar se hace 3n + 1.
// ¿Qué número entre 1 y 30 tarda más en llegar a 1?
// Demuestra: while con if/else dentro y modificar un parámetro.
int pasos(int n) {
  int k = 0;
  while (n != 1) {
    if (n % 2 == 0) n = n / 2;
    else n = 3 * n + 1;
    k++;
  }
  return k;
}

int main() {
  int n;
  int mejor = 1;
  for (n = 1; n <= 30; n++) {
    if (pasos(n) > pasos(mejor)) mejor = n;
  }
  printf("entre 1 y 30, el que más tarda es %d: %d pasos\n", mejor, pasos(mejor));
  return 0;
}
