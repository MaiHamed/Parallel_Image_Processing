
#include "common.hpp"
#include <thread>

int main(int argc, char** argv) {

    if (argc < 3 || argc > 4) {
        std::cerr << "usage: " << argv[0]
                  << " in.pgm out.pgm [threads]\n";
        return 1;
    }

    Image in, out;

    if (!read_pgm(argv[1], in)) {
        std::cerr << "cannot read input\n";
        return 1;
    }

    if (in.w <= 0 || in.h <= 0) {
        std::cerr << "invalid image dimensions\n";
        return 1;
    }

    unsigned int numThreads = std::thread::hardware_concurrency();

    if (numThreads == 0) {
        numThreads = 1;
    }

    if (argc == 4) {
        try {
            std::string arg = argv[3];
            size_t pos = 0;

            int requested = std::stoi(arg, &pos);

            if (pos != arg.size() || requested <= 0) {
                std::cerr << "invalid thread count\n";
                return 1;
            }

            numThreads = requested;
        }
        catch (...) {
            std::cerr << "invalid thread count\n";
            return 1;
        }
    }

    numThreads = std::min(numThreads, (unsigned int)in.h);

    out = in;

    Timer t;

    std::vector<std::thread> threads;

    threads.reserve(numThreads);

    for (unsigned int i = 0; i < numThreads; ++i) {

        int startRow = (int)(i * in.h / numThreads);
        int endRow   = (int)((i + 1) * in.h / numThreads);

        threads.emplace_back(
            sharpen_rows,
            in.px.data(),
            out.px.data(),
            in.w,
            in.h,
            startRow,
            endRow
        );
    }

    for (auto& th : threads) {
        th.join();
    }

    report("std_thread", in.w, in.h, numThreads, t.ms());

    if (!write_pgm(argv[2], out)) {
        std::cerr << "cannot write output\n";
        return 1;
    }

    return 0;
}
