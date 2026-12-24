# SPDX-FileCopyrightText: 2026 Mira Studio contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Mira Studio release build for Windows: Blender's release configuration,
# minus the GPU render kernels (they need the CUDA, HIP and oneAPI toolkits and
# several extra hours of compiling). Cycles renders on the CPU in this build.
#
#   cmake -C mira/build/mira_windows_release.cmake -S . -B ../build

include(${CMAKE_CURRENT_LIST_DIR}/../../build_files/cmake/config/blender_release.cmake)

set(WITH_CYCLES_CUDA_BINARIES    OFF CACHE BOOL "" FORCE)
set(WITH_CYCLES_HIP_BINARIES     OFF CACHE BOOL "" FORCE)
set(WITH_CYCLES_ONEAPI_BINARIES  OFF CACHE BOOL "" FORCE)
set(WITH_CYCLES_DEVICE_OPTIX     OFF CACHE BOOL "" FORCE)
set(WITH_CYCLES_DEVICE_HIPRT     OFF CACHE BOOL "" FORCE)
set(WITH_CYCLES_DEVICE_ONEAPI    OFF CACHE BOOL "" FORCE)
set(WITH_BUILDINFO               OFF CACHE BOOL "" FORCE)
set(WITH_GTESTS                  OFF CACHE BOOL "" FORCE)
