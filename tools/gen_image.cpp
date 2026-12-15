// Generates a deterministic synthetic grayscale PGM test image (gradients + shapes + noise).
// Usage: gen_image <width> <height> <out.pgm>
#include "common.hpp"
#include <cmath>
int main(int argc, char** argv) {
    if (argc < 4) { std::cerr << "usage: gen_image W H out.pgm\n"; return 1; }
    Image img; img.w = std::atoi(argv[1]); img.h = std::atoi(argv[2]);
    img.px.resize((size_t)img.w * img.h);
    uint32_t s = 12345;
    for (int y = 0; y < img.h; ++y)
        for (int x = 0; x < img.w; ++x) {
            s = s * 1664525u + 1013904223u;
            double v = 128 + 60 * std::sin(x * 0.02) + 50 * std::cos(y * 0.015);
            if (((x / 64) + (y / 64)) % 2 == 0) v += 25;
            v += (int)((s >> 24) % 16) - 8;
            img.px[(size_t)y * img.w + x] = clamp8((int)v);
        }
    return write_pgm(argv[3], img) ? 0 : 1;
}
