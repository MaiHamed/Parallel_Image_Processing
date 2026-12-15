// Member 5: GCC automatic parallelization.
// NO pragmas, NO threading code. GCC is asked to parallelize the loop by itself via
//   -O3 -ftree-parallelize-loops=N -fopt-info-loop-optimized -fopt-info-loop-missed
// (see Makefile). The number of runtime threads is controlled with OMP_NUM_THREADS.
// The loop is written inline here (not via the shared helper) and uses __restrict so
// GCC can prove that the iterations are independent.
#include "common.hpp"

static void sharpen_auto(const uint8_t* __restrict in, uint8_t* __restrict out, int w, int h) {
    for (int y = 1; y < h - 1; ++y) {
        for (int x = 1; x < w - 1; ++x) {
            int v = 5 * in[y * w + x] - in[y * w + x - 1] - in[y * w + x + 1]
                  - in[(y - 1) * w + x] - in[(y + 1) * w + x];
            out[y * w + x] = v < 0 ? 0 : (v > 255 ? 255 : v);
        }
    }
}

int main(int argc, char** argv) {
    if (argc < 3) { std::cerr << "usage: OMP_NUM_THREADS=N " << argv[0] << " in.pgm out.pgm\n"; return 1; }
    Image in, out;
    if (!read_pgm(argv[1], in)) { std::cerr << "cannot read input\n"; return 1; }
    out = in;   // borders stay unchanged (copied)
    const char* env = std::getenv("OMP_NUM_THREADS");
    int threads = env ? std::atoi(env) : 1;
    Timer t;
    sharpen_auto(in.px.data(), out.px.data(), in.w, in.h);
    report("gcc_auto", in.w, in.h, threads, t.ms());
    write_pgm(argv[2], out);
}
