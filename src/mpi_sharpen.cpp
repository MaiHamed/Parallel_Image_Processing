#include "common.hpp"
#include <mpi.h>

int main(int argc, char** argv) {
    MPI_Init(&argc, &argv);
    int rank = 0, procs = 1;
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &procs);

    if (argc < 3) {
        if (rank == 0) std::cerr << "usage: mpirun -np P " << argv[0] << " in.pgm out.pgm\n";
        MPI_Finalize();
        return 1;
    }

    Image img;
    int dims[2] = {0, 0};
    if (rank == 0 && read_pgm(argv[1], img) && img.w > 0 && img.h > 0) {
        dims[0] = img.w;
        dims[1] = img.h;
    }
    MPI_Bcast(dims, 2, MPI_INT, 0, MPI_COMM_WORLD);
    const int w = dims[0], h = dims[1];
    if (w == 0) {
        if (rank == 0) std::cerr << "cannot read input\n";
        MPI_Finalize();
        return 1;
    }

    std::vector<int> counts(procs), displs(procs);
    for (int r = 0, row = 0; r < procs; ++r) {
        const int rows = h / procs + (r < h % procs ? 1 : 0);
        counts[r] = rows * w;
        displs[r] = row * w;
        row += rows;
    }
    const int my_rows = counts[rank] / w;
    const int first_row = displs[rank] / w;
    const int active = std::min(procs, h);

    std::vector<uint8_t> local((size_t)(my_rows + 2) * w, 0);
    std::vector<uint8_t> result((size_t)std::max(my_rows, 1) * w);
    uint8_t* body = local.data() + w;

    const int up = (rank > 0 && rank < active) ? rank - 1 : MPI_PROC_NULL;
    const int down = (rank + 1 < active) ? rank + 1 : MPI_PROC_NULL;

    MPI_Barrier(MPI_COMM_WORLD);
    const double t0 = MPI_Wtime();

    MPI_Scatterv(rank == 0 ? img.px.data() : nullptr, counts.data(), displs.data(), MPI_UNSIGNED_CHAR,
                 body, counts[rank], MPI_UNSIGNED_CHAR, 0, MPI_COMM_WORLD);

    if (my_rows > 0) {
        MPI_Sendrecv(body, w, MPI_UNSIGNED_CHAR, up, 0,
                     body + (size_t)my_rows * w, w, MPI_UNSIGNED_CHAR, down, 0,
                     MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        MPI_Sendrecv(body + (size_t)(my_rows - 1) * w, w, MPI_UNSIGNED_CHAR, down, 1,
                     local.data(), w, MPI_UNSIGNED_CHAR, up, 1,
                     MPI_COMM_WORLD, MPI_STATUS_IGNORE);

        for (int i = 0; i < my_rows; ++i) {
            const int y = first_row + i;
            const bool border = (y == 0 || y == h - 1);
            const uint8_t* cur = body + (size_t)i * w;
            sharpen_row(cur - w, cur, cur + w, result.data() + (size_t)i * w, w, border);
        }
    }

    MPI_Gatherv(result.data(), counts[rank], MPI_UNSIGNED_CHAR,
                rank == 0 ? img.px.data() : nullptr, counts.data(), displs.data(),
                MPI_UNSIGNED_CHAR, 0, MPI_COMM_WORLD);
    const double ms = (MPI_Wtime() - t0) * 1000.0;

    int status = 0;
    if (rank == 0) {
        if (!write_pgm(argv[2], img)) {
            std::cerr << "cannot write output\n";
            status = 1;
        } else {
            report("mpi", w, h, procs, ms);
        }
    }
    MPI_Finalize();
    return status;
}
