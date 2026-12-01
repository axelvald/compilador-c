int limite = 5;

int main() {
  int i = 0;
  int pares = 0;
  while (i < limite * 2 && i >= 0) {
    if (i % 2 == 0) pares += 1;
    i++;
  }
  printf("pares: %d de %d\n", pares, i);
  return pares;
}
