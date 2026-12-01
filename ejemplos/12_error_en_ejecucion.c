// Compila sin errores, pero falla al ejecutarse: en la cuarta vuelta el
// divisor vale 0. El compilador no puede saberlo de antemano; la máquina
// virtual lo detecta y detiene el programa.
int main() {
  int i;
  for (i = 3; i >= 0; i--) {
    printf("12 / %d = %d\n", i, 12 / i);
  }
  return 0;
}
