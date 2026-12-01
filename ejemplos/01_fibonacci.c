#include <stdio.h>

int fib(int n) {
  if (n < 2) return n;
  return fib(n - 1) + fib(n - 2);
}

int main() {
  int i;
  int total = 0;
  for (i = 0; i < 10; i++) {
    printf("fib(%d) = %d\n", i, fib(i));
    total += fib(i);
  }
  printf("suma = %d\n", total * 2 + 3 * 4);
  return 0;
}
