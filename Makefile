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

# Separate reports retain diagnostics from the shared kernel in common.hpp.
GCC_ROWS := $(addprefix rows-,$(GCC_AUTO_THREADS))
GCC_BUILDS := $(foreach n,$(GCC_AUTO_THREADS),auto-$(n) hinted-$(n)) $(GCC_ROWS)
gcc_auto: $(GCC_BUILDS)
.PHONY: gcc_rows
gcc_rows: $(GCC_ROWS)

hinted-%: EXTRA_FLAGS = -DGCC_HINTED
rows-%: EXTRA_FLAGS = -DGCC_ROWS
$(GCC_BUILDS): COUNT = $(lastword $(subst -, ,$@))
$(GCC_BUILDS): src/gcc_auto.cpp include/common.hpp FORCE
	@mkdir -p $(BIN) results/gcc_auto
	$(CXX) $(CXXFLAGS) $(EXTRA_FLAGS) -DGCC_AUTO_THREADS=$(COUNT) -ftree-parallelize-loops=$(COUNT) \
	  -fopt-info-loop-optimized-missed=results/gcc_auto/$@.txt \
	  -fdump-tree-parloops-details=results/gcc_auto/$@-details.txt \
	  $< -o $(BIN)/gcc_$(subst -,_,$@)

.PHONY: FORCE
FORCE:

sequential openmp pthreads: | dirs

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
