// Member 4: MPI. Run: mpirun -np <P> bin/mpi_sharpen <in.pgm> <out.pgm>
// Rank 0 reads the image, scatters row blocks WITH one halo row above/below
// (overlapping Scatterv), every rank sharpens its own rows, rank 0 gathers.
// Timing includes communication (scatter + gather) because that is MPI's real cost.
#include "common.hpp"
#include <mpi.h>

int main(int argc, char** argv) {
    MPI_Init(&argc, &argv);
    int rank, P;
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &P);
    if (argc < 3) {
        if (rank == 0) std::cerr << "usage: mpirun -np P " << argv[0] << " in.pgm out.pgm\n";
        MPI_Finalize(); return 1;
    }
    Image in, out;
    int dims[2] = {0, 0};
    if (rank == 0) {
        if (!read_pgm(argv[1], in)) { std::cerr << "cannot read input\n"; MPI_Abort(MPI_COMM_WORLD, 1); }
        out = in;
        dims[0] = in.w; dims[1] = in.h;
    }
    MPI_Bcast(dims, 2, MPI_INT, 0, MPI_COMM_WORLD);
    const int w = dims[0], h = dims[1];

    // Row partition and halo-extended partition for every rank.
    std::vector<int> r0(P), r1(P), sendcnt(P), sdispl(P), gcnt(P), gdispl(P);
    int base = h / P, rem = h % P, row = 0;
    for (int i = 0; i < P; ++i) {
        int cnt = base + (i < rem ? 1 : 0);
        r0[i] = row; r1[i] = row + cnt; row = r1[i];
        int lo = std::max(r0[i] - 1, 0), hi = std::min(r1[i] + 1, h);
        sendcnt[i] = (hi - lo) * w;   sdispl[i] = lo * w;
        gcnt[i] = cnt * w;            gdispl[i] = r0[i] * w;
    }
    int lo = std::max(r0[rank] - 1, 0), hi = std::min(r1[rank] + 1, h);
    std::vector<uint8_t> local((size_t)(hi - lo) * w), result((size_t)(r1[rank] - r0[rank]) * w);

    MPI_Barrier(MPI_COMM_WORLD);
    double t0 = MPI_Wtime();
    MPI_Scatterv(rank == 0 ? in.px.data() : nullptr, sendcnt.data(), sdispl.data(), MPI_UINT8_T,
                 local.data(), (int)local.size(), MPI_UINT8_T, 0, MPI_COMM_WORLD);

    for (int y = r0[rank]; y < r1[rank]; ++y) {
        bool border = (y == 0 || y == h - 1);
        const uint8_t* cur  = local.data() + (size_t)(y - lo) * w;
        const uint8_t* prev = border ? cur : cur - w;
        const uint8_t* next = border ? cur : cur + w;
        sharpen_row(prev, cur, next, result.data() + (size_t)(y - r0[rank]) * w, w, border);
    }

    MPI_Gatherv(result.data(), (int)result.size(), MPI_UINT8_T,
                rank == 0 ? out.px.data() : nullptr, gcnt.data(), gdispl.data(), MPI_UINT8_T,
                0, MPI_COMM_WORLD);
    MPI_Barrier(MPI_COMM_WORLD);
    double ms = (MPI_Wtime() - t0) * 1000.0;

    if (rank == 0) {
        report("mpi", w, h, P, ms);
        write_pgm(argv[2], out);
    }
    MPI_Finalize();
}
