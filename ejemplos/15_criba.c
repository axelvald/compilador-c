// Criba de Eratóstenes: encuentra los primos hasta 100 tachando los múltiplos de cada primo.
// Demuestra: un arreglo de char usado como tabla de sí/no, for anidados y continue.
int main() {
  char tachado[101] = {0};
  int i;
  int j;
  int cuantos = 0;
  for (i = 2; i * i <= 100; i++) {
    if (tachado[i]) continue;
    for (j = i * i; j <= 100; j += i) tachado[j] = 1;
  }
  for (i = 2; i <= 100; i++) {
    if (tachado[i]) continue;
    printf("%d ", i);
    cuantos++;
  }
  printf("\n%d primos entre 2 y 100\n", cuantos);
  return 0;
}
