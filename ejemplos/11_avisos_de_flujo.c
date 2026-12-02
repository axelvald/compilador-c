// Compila y se ejecuta, pero el análisis de flujo detecta dos posibles problemas.
int signo(int n) {
  if (n > 0) return 1;
  if (n < 0) return -1;
}   // aviso: si n es 0, la función llega al final sin devolver nada

int main() {
  int x;
  int c = signo(0);
  if (c) x = 10;
  printf("x = %d\n", x);   // aviso: si c es 0, x nunca recibió un valor
  return 0;
}
