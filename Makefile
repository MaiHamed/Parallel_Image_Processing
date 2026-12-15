CXX      := g++
MPICXX   := mpicxx
CXXFLAGS := -O2 -std=c++17 -Wall -Wextra -Iinclude
BIN      := bin
GCC_AUTO_N ?= 4

all: dirs sequential openmp pthreads std_thread gcc_auto tools mpi

dirs:
	@mkdir -p $(BIN) results

sequential: src/sequential.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) $< -o $(BIN)/$@

openmp: src/openmp.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) -fopenmp $< -o $(BIN)/$@

pthreads: src/pthreads.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) -pthread $< -o $(BIN)/$@

std_thread: src/std_thread.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) -pthread $< -o $(BIN)/$@

# GCC auto-parallelization: loops are parallelized by the compiler (uses libgomp at runtime).
# The optimization report is saved to results/gcc_autopar_report.txt
gcc_auto: src/gcc_auto.cpp include/common.hpp
	$(CXX) -O3 -std=c++17 -Iinclude -ftree-parallelize-loops=$(GCC_AUTO_N) \
	  -fopt-info-loop-optimized -fopt-info-loop-missed -fopenmp $< -o $(BIN)/$@ \
	  2>&1 | grep 'gcc_auto.cpp' > results/gcc_autopar_report.txt || true
	@echo "GCC report written to results/gcc_autopar_report.txt"

mpi: src/mpi_sharpen.cpp include/common.hpp
	-$(MPICXX) $(CXXFLAGS) $< -o $(BIN)/mpi_sharpen || echo "MPI not found: install OpenMPI (see README)"

tools: tools/gen_image.cpp tools/compare.cpp include/common.hpp
	$(CXX) $(CXXFLAGS) tools/gen_image.cpp -o $(BIN)/gen_image
	$(CXX) $(CXXFLAGS) tools/compare.cpp -o $(BIN)/compare

images: tools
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
	rm -rf $(BIN) results/*.csv results/*.txt results/*.png images/*.pgm

.PHONY: all dirs sequential openmp pthreads std_thread gcc_auto mpi tools images test bench clean
