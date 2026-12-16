// Member 2: POSIX Threads. Usage: pthreads <in.pgm> <out.pgm> [threads]
#include "common.hpp"
#include <pthread.h>
#include <unistd.h>
#include <charconv>
#include <exception>
#include <filesystem>
#include <system_error>

namespace fs = std::filesystem;

static const int DEFAULT_THREADS = 4;

// Everything one worker needs: the shared buffers and its own rows [row_begin, row_end).
struct WorkerTask {
    const uint8_t* in;
    uint8_t* out;
    int w, h;
    int row_begin, row_end;
};

static void* sharpen_worker(void* arg) {
    const WorkerTask* task = static_cast<const WorkerTask*>(arg);
    sharpen_rows(task->in, task->out, task->w, task->h, task->row_begin, task->row_end);
    return nullptr;
}

// Accepts only a whole positive integer that fits in int ("4", not "0", "-1", "2.5" or "4x").
static bool parse_threads(const char* text, int& threads) {
    const char* end = text + std::strlen(text);
    const std::from_chars_result result = std::from_chars(text, end, threads);
    return result.ec == std::errc() && result.ptr == end && threads > 0;
}

// Splits rows [0, h) into contiguous blocks, one per worker. The first (h % workers)
// blocks get one extra row, so block sizes never differ by more than one row.
static std::vector<WorkerTask> partition_rows(const Image& in, Image& out, int workers) {
    std::vector<WorkerTask> tasks(workers);
    const int base_rows = in.h / workers;
    const int remainder = in.h % workers;
    int row = 0;
    for (int i = 0; i < workers; ++i) {
        const int rows = base_rows + (i < remainder ? 1 : 0);
        tasks[i] = {in.px.data(), out.px.data(), in.w, in.h, row, row + rows};
        row += rows;
    }
    return tasks;
}

// Creates one thread per task and waits for all of them. Returns false if any thread
// could not be created; the output is then incomplete and must not be used.
//
// No mutex is needed: the input is only read, and every worker writes different rows.
// The joins are needed so that all rows are finished and visible to the main thread
// before it uses the output, and so that tasks and buffers outlive the workers.
static bool run_workers(std::vector<WorkerTask>& tasks, std::vector<pthread_t>& ids) {
    size_t created = 0;
    int create_error = 0;
    while (created < tasks.size()) {
        create_error = pthread_create(&ids[created], nullptr, sharpen_worker, &tasks[created]);
        if (create_error != 0) break;
        ++created;
    }

    // Join only the threads that really started.
    for (size_t i = 0; i < created; ++i) {
        const int join_error = pthread_join(ids[i], nullptr);
        if (join_error != 0) {
            // The worker may still be using the buffers, so returning (and freeing them)
            // is unsafe. End the process at once without running destructors.
            std::cerr << "pthread_join failed: " << std::strerror(join_error) << "\n";
            std::_Exit(EXIT_FAILURE);
        }
    }

    if (create_error != 0) {
        std::cerr << "pthread_create failed after " << created << " of " << tasks.size()
                  << " threads: " << std::strerror(create_error) << "\n";
        return false;
    }
    return true;
}

// read_pgm() allocates width * height bytes before it reads them, so first check that the
// size is positive and that the file is big enough to really contain that many pixels.
static bool has_valid_size(const std::string& path) {
    std::ifstream file(path, std::ios::binary);
    std::string magic;
    int w = 0, h = 0;
    if (!(file >> magic >> w >> h) || w <= 0 || h <= 0) return false;
    std::error_code error;
    const std::uintmax_t file_size = fs::file_size(path, error);
    return !error && static_cast<std::uintmax_t>(w) * static_cast<std::uintmax_t>(h) < file_size;
}

// Writes to a temporary file next to the destination and renames it only when it is
// complete, so a failed save never leaves a partial image or destroys an existing one.
static bool save_image(const std::string& path, const Image& img) {
    std::error_code error;
    fs::path target = path;
    if (fs::exists(target, error)) {
        // Replace only regular files that we are allowed to write; keep symbolic links.
        if (!fs::is_regular_file(target, error) || access(path.c_str(), W_OK) != 0) return false;
        target = fs::canonical(target, error);
        if (error) return false;
    }
    const std::string temp = target.string() + ".tmp" + std::to_string(getpid());

    // The size check catches errors that happen when write_pgm() closes the file.
    const std::string header =
        "P5\n" + std::to_string(img.w) + " " + std::to_string(img.h) + "\n255\n";
    if (write_pgm(temp, img) && fs::file_size(temp, error) == header.size() + img.px.size()) {
        fs::rename(temp, target, error);
        if (!error) return true;
    }
    fs::remove(temp, error);
    return false;
}

static int run(int argc, char** argv) {
    if (argc < 3 || argc > 4) {
        std::cerr << "usage: " << argv[0] << " in.pgm out.pgm [threads]\n";
        return 1;
    }
    int threads = DEFAULT_THREADS;
    if (argc == 4 && !parse_threads(argv[3], threads)) {
        std::cerr << "invalid thread count '" << argv[3] << "': expected a positive integer\n";
        return 1;
    }

    Image in;
    if (!has_valid_size(argv[1]) || !read_pgm(argv[1], in)) {
        std::cerr << "cannot read input: missing, damaged or not an 8-bit P5 PGM file\n";
        return 1;
    }
    Image out = in;

    // More workers than rows would leave some threads with nothing to do.
    const int workers = std::min(threads, in.h);
    if (workers < threads)
        std::cerr << "note: using " << workers << " workers for " << in.h << " rows ("
                  << threads << " requested)\n";

    std::vector<WorkerTask> tasks = partition_rows(in, out, workers);
    std::vector<pthread_t> ids(workers);

    // Timed region: thread creation, sharpening and joining. No allocation or file I/O.
    Timer timer;
    const bool completed = run_workers(tasks, ids);
    const double ms = timer.ms();

    if (!completed) return 1;
    if (!save_image(argv[2], out)) { std::cerr << "cannot write output\n"; return 1; }

    // Printed last, so a CSV line always means a complete, saved result.
    // The thread column is the requested count, which is what benchmark.sh records.
    report("pthreads", in.w, in.h, threads, ms);
    return 0;
}

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception& e) {   // e.g. not enough memory for the image
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
}
