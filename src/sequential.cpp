// Sequential baseline. Usage: sequential <in.pgm> <out.pgm>
#include "common.hpp"
int main(int argc, char** argv) {
    if (argc < 3) { std::cerr << "usage: " << argv[0] << " in.pgm out.pgm\n"; return 1; }
    Image in, out;
    if (!read_pgm(argv[1], in)) { std::cerr << "cannot read input\n"; return 1; }
    out = in;
    Timer t;
    sharpen_rows(in.px.data(), out.px.data(), in.w, in.h, 0, in.h);
    report("sequential", in.w, in.h, 1, t.ms());
    write_pgm(argv[2], out);
}
