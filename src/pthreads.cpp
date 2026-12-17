#include "common.hpp"
#include <pthread.h>
#include <unistd.h>
#include <charconv>
#include <exception>
#include <filesystem>
#include <system_error>

namespace fs = std::filesystem;

static const int DEFAULT_THREADS = 4;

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

static bool parse_threads(const char* text, int& threads) {
    const char* end = text + std::strlen(text);
    const std::from_chars_result result = std::from_chars(text, end, threads);
    return result.ec == std::errc() && result.ptr == end && threads > 0;
}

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

static bool run_workers(std::vector<WorkerTask>& tasks, std::vector<pthread_t>& ids) {
    size_t created = 0;
    int create_error = 0;
    while (created < tasks.size()) {
        create_error = pthread_create(&ids[created], nullptr, sharpen_worker, &tasks[created]);
        if (create_error != 0) break;
        ++created;
    }

    for (size_t i = 0; i < created; ++i) {
        const int join_error = pthread_join(ids[i], nullptr);
        if (join_error != 0) {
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

static bool has_valid_size(const std::string& path) {
    std::ifstream file(path, std::ios::binary);
    std::string magic;
    int w = 0, h = 0;
    if (!(file >> magic >> w >> h) || w <= 0 || h <= 0) return false;
    std::error_code error;
    const std::uintmax_t file_size = fs::file_size(path, error);
    return !error && static_cast<std::uintmax_t>(w) * static_cast<std::uintmax_t>(h) < file_size;
}

static bool save_image(const std::string& path, const Image& img) {
    std::error_code error;
    fs::path target = path;
    if (fs::exists(target, error)) {
        if (!fs::is_regular_file(target, error) || access(path.c_str(), W_OK) != 0) return false;
        target = fs::canonical(target, error);
        if (error) return false;
    }
    const std::string temp = target.string() + ".tmp" + std::to_string(getpid());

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

    const int workers = std::min(threads, in.h);
    if (workers < threads)
        std::cerr << "note: using " << workers << " workers for " << in.h << " rows ("
                  << threads << " requested)\n";

    std::vector<WorkerTask> tasks = partition_rows(in, out, workers);
    std::vector<pthread_t> ids(workers);

    Timer timer;
    const bool completed = run_workers(tasks, ids);
    const double ms = timer.ms();

    if (!completed) return 1;
    if (!save_image(argv[2], out)) { std::cerr << "cannot write output\n"; return 1; }

    report("pthreads", in.w, in.h, threads, ms);
    return 0;
}

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
}
