// Dibuja una pirámide de asteriscos.
// Demuestra: bucles anidados, una función auxiliar void y caracteres con %c.
void repetir(char c, int veces) {
  int i;
  for (i = 0; i < veces; i++) printf("%c", c);
}

int main() {
  int altura = 5;
  int fila;
  for (fila = 1; fila <= altura; fila++) {
    repetir(' ', altura - fila);
    repetir('*', 2 * fila - 1);
    printf("\n");
  }
  return 0;
}
