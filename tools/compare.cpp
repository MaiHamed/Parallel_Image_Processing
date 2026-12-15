// Correctness check. Usage: compare <reference.pgm> <test.pgm>   (exit 0 = identical)
#include "common.hpp"
int main(int argc, char** argv) {
    if (argc < 3) { std::cerr << "usage: compare ref.pgm test.pgm\n"; return 2; }
    Image a, b;
    if (!read_pgm(argv[1], a) || !read_pgm(argv[2], b)) { std::cerr << "read error\n"; return 2; }
    if (a.w != b.w || a.h != b.h) { std::cout << "DIFFERENT SIZE\n"; return 1; }
    size_t diff = 0;
    for (size_t i = 0; i < a.px.size(); ++i) diff += (a.px[i] != b.px[i]);
    if (diff) { std::cout << "MISMATCH: " << diff << " pixels differ\n"; return 1; }
    std::cout << "OK: identical\n";
    return 0;
}
