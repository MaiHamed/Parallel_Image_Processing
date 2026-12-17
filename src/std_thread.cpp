
#include "common.hpp"
#include <thread>

int main(int argc, char** argv) {

    // Step 1: Check command-line arguments
    if (argc < 3 || argc > 4) {
        std::cerr << "usage: " << argv[0]
                  << " in.pgm out.pgm [threads]\n";
        return 1;
    }

    // Step 2: Read the input image
    Image in, out;

    if (!read_pgm(argv[1], in)) {
        std::cerr << "cannot read input\n";
        return 1;
    }

    if (in.w <= 0 || in.h <= 0) {
        std::cerr << "invalid image dimensions\n";
        return 1;
    }

    // Step 3: Determine the number of threads
    unsigned int numThreads = std::thread::hardware_concurrency();

    // hardware_concurrency() may return 0
    if (numThreads == 0) {
        numThreads = 1;
    }

    // Allow the user to specify the number of threads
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

    // Do not create more threads than image rows
    numThreads = std::min(numThreads, (unsigned int)in.h);

    // Step 4: Prepare the output image
    out = in;

    // Step 5: Start timing
    Timer t;

    // Step 6: Create threads and distribute image rows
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

    // Step 7: Wait for all threads to finish
    for (auto& th : threads) {
        th.join();
    }

    // Step 8: Report execution time
    report("std_thread", in.w, in.h, numThreads, t.ms());

    // Step 9: Save the sharpened image
    if (!write_pgm(argv[2], out)) {
        std::cerr << "cannot write output\n";
        return 1;
    }

    return 0;
}
