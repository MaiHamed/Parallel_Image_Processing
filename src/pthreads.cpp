// Member 2: POSIX Threads. Usage: pthreads <in.pgm> <out.pgm> [threads]
#include "common.hpp"
#include <pthread.h>

struct Task { const uint8_t* in; uint8_t* out; int w, h, r0, r1; };

static void* worker(void* arg) {
    Task* t = static_cast<Task*>(arg);
    sharpen_rows(t->in, t->out, t->w, t->h, t->r0, t->r1);
    return nullptr;
}

int main(int argc, char** argv) {
    if (argc < 3) { std::cerr << "usage: " << argv[0] << " in.pgm out.pgm [threads]\n"; return 1; }
    int threads = argc > 3 ? std::atoi(argv[3]) : 4;
    if (threads < 1) threads = 1;
    Image in, out;
    if (!read_pgm(argv[1], in)) { std::cerr << "cannot read input\n"; return 1; }
    out = in;
    std::vector<pthread_t> ids(threads);
    std::vector<Task> tasks(threads);
    Timer t;
    // Block distribution of rows; remainder rows go to the first threads.
    int base = in.h / threads, rem = in.h % threads, row = 0;
    for (int i = 0; i < threads; ++i) {
        int cnt = base + (i < rem ? 1 : 0);
        tasks[i] = {in.px.data(), out.px.data(), in.w, in.h, row, row + cnt};
        row += cnt;
        pthread_create(&ids[i], nullptr, worker, &tasks[i]);
    }
    for (int i = 0; i < threads; ++i) pthread_join(ids[i], nullptr);
    report("pthreads", in.w, in.h, threads, t.ms());
    write_pgm(argv[2], out);
}
