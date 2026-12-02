// Algoritmo de Euclides: máximo común divisor y mínimo común múltiplo.
// Demuestra: recursión, una función que llama a otra y el orden de evaluación
// de * y / (de izquierda a derecha).
int mcd(int a, int b) {
  if (b == 0) return a;
  return mcd(b, a % b);
}

int mcm(int a, int b) {
  return a / mcd(a, b) * b;
}

int main() {
  printf("mcd(84, 36) = %d\n", mcd(84, 36));
  printf("mcm(4, 6)   = %d\n", mcm(4, 6));
  printf("mcm(21, 6)  = %d\n", mcm(21, 6));
  return 0;
}
