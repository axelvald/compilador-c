// Adivina el número: el programa "piensa" un número y responde a cada intento.
// Demuestra: un juego con scanf, while (1), if / else if y break.
// Entrada de ejemplo (los intentos): la del archivo 16_adivina_el_numero.entrada
int main() {
  int semilla = 1234;
  int secreto = semilla * 37 % 100 + 1;    // un número del 1 al 100
  int intento;
  int intentos = 0;
  printf("Pensé un número del 1 al 100.\n");
  while (1) {
    if (scanf("%d", &intento) != 1) {
      printf("Se acabaron los intentos. Era el %d.\n", secreto);
      break;
    }
    intentos++;
    if (intento < secreto) printf("%d: es mayor\n", intento);
    else if (intento > secreto) printf("%d: es menor\n", intento);
    else {
      printf("%d: ¡correcto! en %d intentos\n", intento, intentos);
      break;
    }
  }
  return 0;
}
