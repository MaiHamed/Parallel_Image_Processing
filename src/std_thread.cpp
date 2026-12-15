// Member 3: C++ std::thread. Usage: std_thread <in.pgm> <out.pgm> [threads]
#include "common.hpp"
#include <thread>
int main(int argc, char** argv) {
    if (argc < 3) { std::cerr << "usage: " << argv[0] << " in.pgm out.pgm [threads]\n"; return 1; }
    int threads = argc > 3 ? std::atoi(argv[3]) : (int)std::thread::hardware_concurrency();
    if (threads < 1) threads = 1;
    Image in, out;
    if (!read_pgm(argv[1], in)) { std::cerr << "cannot read input\n"; return 1; }
    out = in;
    std::vector<std::thread> pool;
    Timer t;
    int base = in.h / threads, rem = in.h % threads, row = 0;
    for (int i = 0; i < threads; ++i) {
        int cnt = base + (i < rem ? 1 : 0);
        int r0 = row, r1 = row + cnt;
        row = r1;
        pool.emplace_back([&, r0, r1] {
            sharpen_rows(in.px.data(), out.px.data(), in.w, in.h, r0, r1);
        });
    }
    for (auto& th : pool) th.join();
    report("std_thread", in.w, in.h, threads, t.ms());
    write_pgm(argv[2], out);
}
