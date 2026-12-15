// Shared helpers: PGM image I/O, timing, and the sharpening kernel.
// All five implementations use exactly the same kernel so results are comparable.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <string>
#include <vector>
#include <fstream>
#include <iostream>

struct Image {
    int w = 0, h = 0;
    std::vector<uint8_t> px;   // grayscale, row-major, w*h
};

// ---- Binary PGM (P5) reader / writer -------------------------------------
inline bool read_pgm(const std::string& path, Image& img) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    std::string magic; int maxv;
    f >> magic >> img.w >> img.h >> maxv;
    if (magic != "P5" || maxv != 255) return false;
    f.get();
    img.px.resize((size_t)img.w * img.h);
    f.read(reinterpret_cast<char*>(img.px.data()), img.px.size());
    return (bool)f;
}
inline bool write_pgm(const std::string& path, const Image& img) {
    std::ofstream f(path, std::ios::binary);
    if (!f) return false;
    f << "P5\n" << img.w << " " << img.h << "\n255\n";
    f.write(reinterpret_cast<const char*>(img.px.data()), img.px.size());
    return (bool)f;
}

// ---- Timer ----------------------------------------------------------------
struct Timer {
    std::chrono::high_resolution_clock::time_point t0 = std::chrono::high_resolution_clock::now();
    double ms() const {
        return std::chrono::duration<double, std::milli>(
            std::chrono::high_resolution_clock::now() - t0).count();
    }
};

// ---- Sharpening kernel ------------------------------------------------------
//   0 -1  0
//  -1  5 -1
//   0 -1  0
// Border pixels are copied unchanged.
inline uint8_t clamp8(int v) { return v < 0 ? 0 : (v > 255 ? 255 : (uint8_t)v); }

// Process one output row given pointers to the previous, current and next input rows.
inline void sharpen_row(const uint8_t* prev, const uint8_t* cur, const uint8_t* next,
                        uint8_t* out, int w, bool border_row) {
    if (border_row) { std::memcpy(out, cur, w); return; }
    out[0] = cur[0];
    out[w - 1] = cur[w - 1];
    for (int x = 1; x < w - 1; ++x) {
        int v = 5 * cur[x] - cur[x - 1] - cur[x + 1] - prev[x] - next[x];
        out[x] = clamp8(v);
    }
}

// Process rows [r0, r1) of a full image.
inline void sharpen_rows(const uint8_t* in, uint8_t* out, int w, int h, int r0, int r1) {
    for (int y = r0; y < r1; ++y) {
        bool border = (y == 0 || y == h - 1);
        const uint8_t* cur  = in + (size_t)y * w;
        const uint8_t* prev = border ? cur : cur - w;
        const uint8_t* next = border ? cur : cur + w;
        sharpen_row(prev, cur, next, out + (size_t)y * w, w, border);
    }
}

// ---- Output line (CSV): method,width,height,threads,time_ms -----------------
inline void report(const char* method, int w, int h, int threads, double ms) {
    std::printf("%s,%d,%d,%d,%.4f\n", method, w, h, threads, ms);
}
