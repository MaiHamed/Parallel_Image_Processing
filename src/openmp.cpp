
#include "common.hpp"
#include <omp.h>

int main(int argc, char** argv) {

    if (argc < 3) {
        std::cerr << "usage: openmp <in.pgm> <out.pgm> [threads]\n";
        return 1;
    }

    int threads = argc > 3 ? std::atoi(argv[3]) : omp_get_max_threads();

    if (threads <= 0) {
        std::cerr << "Number of threads must be positive\n";
        return 1;
    }

    omp_set_dynamic(0);
    omp_set_num_threads(threads);

    Image in, out;

    if (!read_pgm(argv[1], in)) {
        std::cerr << "cannot read input\n";
        return 1;
    }

    out = in;

    const int w = in.w;
    const int h = in.h;

    Timer t;

    #pragma omp parallel for schedule(static)
    for (int y = 0; y < h; ++y) {
        sharpen_rows(
            in.px.data(),
            out.px.data(),
            w, h,
            y, y + 1
        );
    }

    report("openmp", w, h, threads, t.ms());

    if (!write_pgm(argv[2], out)) {
        std::cerr << "cannot write output\n";
        return 1;
    }

    return 0;
}
