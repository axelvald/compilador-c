// Números primos menores que 50.
// Demuestra: funciones que devuelven 0/1, for anidado con return temprano, % y ++.
int es_primo(int n) {
  int d;
  if (n < 2) return 0;
  for (d = 2; d * d <= n; d++) {
    if (n % d == 0) return 0;
  }
  return 1;
}

int main() {
  int n;
  int total = 0;
  for (n = 2; n < 50; n++) {
    if (es_primo(n)) {
      printf("%d ", n);
      total++;
    }
  }
  printf("\nhay %d primos menores que 50\n", total);
  return total;
}
