// Búsqueda binaria en un arreglo ordenado: en cada paso descarta la mitad.
// Demuestra: arreglo global con inicializador, while con break y scanf.
// Entrada de ejemplo: la del archivo 14_busqueda_binaria.entrada
int primos[15] = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47};

int buscar(int x) {
  int izq = 0;
  int der = 14;
  int pos = -1;
  while (izq <= der) {
    int medio = (izq + der) / 2;
    if (primos[medio] == x) {
      pos = medio;
      break;
    }
    if (primos[medio] < x) izq = medio + 1;
    else der = medio - 1;
  }
  return pos;
}

int main() {
  int x;
  while (scanf("%d", &x) == 1) {
    int pos = buscar(x);
    if (pos < 0) printf("%d no está en la lista\n", x);
    else printf("%d es el primo número %d\n", x, pos + 1);
  }
  return 0;
}
