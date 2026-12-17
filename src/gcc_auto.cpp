#include "common.hpp"

#ifndef GCC_AUTO_THREADS
#error "Build with make gcc_auto so the reported count matches the GCC flag"
#endif

#ifdef GCC_HINTED
// V2b: separate buffers never overlap. The caller already copied the border.
// Keep this function separate so the aliasing contract is visible to GCC.
__attribute__((noinline))
void sharpen_interior(const uint8_t* __restrict__ in, uint8_t* __restrict__ out,
                      int w, int h) {
    for (int y = 1; y < h - 1; ++y) {
        const size_t offset = static_cast<size_t>(y) * w;
        const auto* row = in + offset;
        sharpen_row(row - w, row, row + w, out + offset, w, false);
    }
}
#endif

#ifdef GCC_ROWS
// V2c: GCC's variable-length array extension exposes the two subscripts
// separately to dependence analysis. Both buffers are contiguous grayscale data.
__attribute__((noinline))
void sharpen_by_rows(const uint8_t* __restrict__ in, uint8_t* __restrict__ out,
                     int w, int h) {
    using Row = uint8_t[w];
    const auto* src = reinterpret_cast<const Row*>(in);
    auto* dst = reinterpret_cast<Row*>(out);
    // The caller copied all four edges before starting the timer.
    for (int y = 1; y < h - 1; ++y) {
        for (int x = 1; x < w - 1; ++x) {
            int v = 5 * src[y][x] - src[y][x - 1] - src[y][x + 1]
                    - src[y - 1][x] - src[y + 1][x];
            dst[y][x] = clamp8(v);
        }
    }
}
#endif

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: " << argv[0] << " in.pgm out.pgm\n";
        return 1;
    }
    Image in;
    if (!read_pgm(argv[1], in) || in.w < 1 || in.h < 1) {
        std::cerr << "cannot read input\n";
        return 1;
    }
    Image out = in;
    Timer timer;
#if defined(GCC_ROWS)
    sharpen_by_rows(in.px.data(), out.px.data(), in.w, in.h);
    const char* method = "gcc_rows";
#elif defined(GCC_HINTED)
    sharpen_interior(in.px.data(), out.px.data(), in.w, in.h);
    const char* method = "gcc_hinted";
#else
    // V2: exactly the sequential kernel, without explicit parallel directives.
    sharpen_rows(in.px.data(), out.px.data(), in.w, in.h, 0, in.h);
    const char* method = "gcc_auto";
#endif
    const double ms = timer.ms();
    if (!write_pgm(argv[2], out)) {
        std::cerr << "cannot write output\n";
        return 1;
    }
    report(method, in.w, in.h, GCC_AUTO_THREADS, ms);
}
