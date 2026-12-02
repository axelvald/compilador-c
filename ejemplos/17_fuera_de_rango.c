// Error clásico: recorrer un arreglo con <= en lugar de <.
// Compila sin errores (el índice es una variable, no se conoce de antemano),
// pero la máquina virtual revisa cada acceso y detiene el programa al
// salirse del arreglo. En C real esto NO se detecta: se lee memoria ajena.
int main() {
  int notas[5] = {8, 9, 7, 10, 6};
  int suma = 0;
  int i;
  for (i = 0; i <= 5; i++) {
    printf("notas[%d] = %d\n", i, notas[i]);
    suma += notas[i];
  }
  printf("promedio: %d\n", suma / 5);
  return 0;
}
