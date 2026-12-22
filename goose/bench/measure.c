#define _GNU_SOURCE
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
int main(int argc, char **argv) {
  if (argc < 2) return 2;
  struct timespec a, b;
  struct rusage r;
  int st;
  clock_gettime(CLOCK_MONOTONIC, &a);
  pid_t pid = fork();
  if (!pid) {
    execv(argv[1], argv + 1);
    perror("exec");
    _exit(127);
  }
  if (pid < 0 || wait4(pid, &st, 0, &r) < 0 || st)
    return 1;
  clock_gettime(CLOCK_MONOTONIC, &b);
  fprintf(stderr, "%.4f %ld\n",
          (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) * 1e-6,
          r.ru_maxrss);
}
