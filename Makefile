# NOTE: on macOS, plain g++ is Apple clang (no -fopenmp, no -ftree-parallelize-loops).
# Install GCC (brew install gcc) and run:  make CXX=g++-14
CXX      ?= g++
MPICXX   ?= mpicxx

# One shared optimization flag set for EVERY version (as promised in the proposal),
# so speedups isolate thread-level parallelism.
OPT      := -O3 -march=native
CXXFLAGS := $(OPT) -std=c++17 -Wall -Wextra -Iinclude
BIN      := bin

# One gcc_auto binary per thread count (-ftree-parallelize-loops fixes it at compile time).
# =1 does not parallelize anything, so it is effectively the sequential reference.
GCC_AUTO_THREADS ?= 1 2 4 8 16

all: dirs sequential openmp pthreads std_thread gcc_auto tools mpi

dirs:
	@mkdir -p $(BIN) results images

sequential: src/sequential.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) $< -o $(BIN)/$@

openmp: src/openmp.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) -fopenmp $< -o $(BIN)/$@

pthreads: src/pthreads.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) -pthread $< -o $(BIN)/$@

std_thread: src/std_thread.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) -pthread $< -o $(BIN)/$@

# GCC auto-parallelization: one binary per thread count -> bin/gcc_auto_<N>
# The optimization reports are collected in results/gcc_autopar_report.txt
gcc_auto: src/gcc_auto.cpp include/common.hpp
	@mkdir -p $(BIN) results
	@: > results/gcc_autopar_report.txt
	@for n in $(GCC_AUTO_THREADS); do \
	  echo "=== -ftree-parallelize-loops=$$n ===" >> results/gcc_autopar_report.txt; \
	  $(CXX) $(OPT) -std=c++17 -Iinclude -ftree-parallelize-loops=$$n \
	    -fopt-info-loop-optimized -fopt-info-loop-missed -fopenmp $< \
	    -o $(BIN)/gcc_auto_$$n 2>&1 | grep 'gcc_auto.cpp' >> results/gcc_autopar_report.txt || true; \
	done
	@echo "GCC reports written to results/gcc_autopar_report.txt"

mpi: src/mpi_sharpen.cpp include/common.hpp
	-$(MPICXX) $(CXXFLAGS) $< -o $(BIN)/mpi_sharpen || echo "MPI not found: install OpenMPI (see README)"

tools: tools/gen_image.cpp tools/compare.cpp include/common.hpp
	@mkdir -p $(BIN)
	$(CXX) $(CXXFLAGS) tools/gen_image.cpp -o $(BIN)/gen_image
	$(CXX) $(CXXFLAGS) tools/compare.cpp -o $(BIN)/compare

images: tools
	@mkdir -p images
	$(BIN)/gen_image 640 480    images/sd.pgm
	$(BIN)/gen_image 1280 720   images/hd.pgm
	$(BIN)/gen_image 1920 1080  images/fhd.pgm
	$(BIN)/gen_image 3840 2160  images/4k.pgm
	$(BIN)/gen_image 7680 4320  images/8k.pgm

test: all
	bash scripts/verify.sh

bench: all images
	bash scripts/benchmark.sh

clean:
	rm -rf $(BIN) results/*.csv results/*.txt results/*.png images/*.pgm tmp

.PHONY: all dirs sequential openmp pthreads std_thread gcc_auto mpi tools images test bench clean
