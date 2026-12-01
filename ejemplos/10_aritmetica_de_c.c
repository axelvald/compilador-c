// La aritmética se comporta como en C, no como en Python.
// Demuestra: desbordamiento de int (32 bits) y de char (8 bits),
// división truncada hacia cero y aritmética con caracteres.
int main() {
  int grande = 2147483647;
  char c = 127;
  printf("int:  %d + 1 = %d   (desborda a 32 bits)\n", grande, grande + 1);
  printf("div:  -7 / 2 = %d, -7 %% 2 = %d   (trunca hacia cero)\n", -7 / 2, -7 % 2);
  c++;
  printf("char: 127 + 1 = %d   (desborda a 8 bits)\n", c);
  printf("char: 'A' + 2 = %c\n", 'A' + 2);
  return 0;
}
