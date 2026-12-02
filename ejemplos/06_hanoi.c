// Torres de Hanói con 3 discos.
// Demuestra: recursión doble, función void con return, parámetros char,
// %c en printf y una variable global modificada desde una función.
int movimientos = 0;

void hanoi(int discos, char origen, char destino, char auxiliar) {
  if (discos == 0) return;
  hanoi(discos - 1, origen, auxiliar, destino);
  movimientos++;
  printf("mover disco %d de %c a %c\n", discos, origen, destino);
  hanoi(discos - 1, auxiliar, destino, origen);
}

int main() {
  hanoi(3, 'A', 'C', 'B');
  printf("total: %d movimientos (2^3 - 1)\n", movimientos);
  return 0;
}
