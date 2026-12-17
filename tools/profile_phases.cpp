#include "common.hpp"
#include <cstdio>

int main(int argc, char** argv) {
    if (argc < 2) { std::cerr << "usage: profile_phases in.pgm [repeats]\n"; return 1; }
    const int reps = argc > 2 ? std::atoi(argv[2]) : 11;
    const char* tmp = "tmp/profile_out.pgm";
    std::vector<double> t[4];
    for (int r = 0; r < reps; ++r) {
        Image in, out;
        Timer a; if (!read_pgm(argv[1], in)) { std::cerr << "cannot read\n"; return 1; }
        t[0].push_back(a.ms());
        Timer b; out = in;                                   t[1].push_back(b.ms());
        Timer c; sharpen_rows(in.px.data(), out.px.data(), in.w, in.h, 0, in.h);
        t[2].push_back(c.ms());
        Timer d; write_pgm(tmp, out);                        t[3].push_back(d.ms());
    }
    const char* names[4] = {"read_pgm", "copy_output", "sharpen", "write_pgm"};
    double med[4], total = 0;
    for (int i = 0; i < 4; ++i) {
        std::sort(t[i].begin(), t[i].end());
        med[i] = t[i][t[i].size() / 2];
        total += med[i];
    }
    std::printf("phase,median_ms,share_pct\n");
    for (int i = 0; i < 4; ++i) std::printf("%s,%.3f,%.1f\n", names[i], med[i], 100 * med[i] / total);
    std::printf("total,%.3f,100.0\n", total);
    std::remove(tmp);
}
