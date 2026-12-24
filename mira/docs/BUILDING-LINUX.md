# Linux test build (Ubuntu 24.04)

This is the quick build used to check Mira Studio during development. It is a
`lite` build with system libraries, without Cycles. Release builds use Blender's
precompiled libraries instead.

```bash
sudo apt install gcc-14 g++-14 ninja-build cmake libx11-dev libxxf86vm-dev libxcursor-dev \
  libxi-dev libxrandr-dev libxinerama-dev libxkbcommon-dev libegl-dev libgl-dev libepoxy-dev \
  libdbus-1-dev zlib1g-dev libzstd-dev libpng-dev libjpeg-dev libtiff-dev libfreetype-dev \
  libopenimageio-dev openimageio-tools libopenexr-dev libimath-dev libtbb-dev libfmt-dev \
  libpugixml-dev libyaml-cpp-dev libexpat1-dev libboost-dev libeigen3-dev libfftw3-dev
sudo mkdir -p /usr/include/opencv4   # Ubuntu's OpenImageIO package expects this folder

# OpenColorIO 2.3 or newer (Ubuntu 24.04 ships 2.1)
git clone --depth 1 -b v2.4.2 https://github.com/AcademySoftwareFoundation/OpenColorIO.git
cmake -S OpenColorIO -B ocio-build -G Ninja -DCMAKE_BUILD_TYPE=Release -DOCIO_BUILD_APPS=OFF \
  -DOCIO_BUILD_TESTS=OFF -DOCIO_BUILD_GPU_TESTS=OFF -DOCIO_BUILD_PYTHON=OFF \
  -DOCIO_INSTALL_EXT_PACKAGES=MISSING -DCMAKE_INSTALL_PREFIX=/opt/ocio
ninja -C ocio-build install

# Mira Studio
CC=gcc-14 CXX=g++-14 cmake -S mira-studio -B build -G Ninja \
  -C mira-studio/build_files/cmake/config/blender_lite.cmake -DCMAKE_BUILD_TYPE=Release \
  -DWITH_GHOST_X11=ON -DWITH_GHOST_WAYLAND=OFF -DWITH_VULKAN_BACKEND=OFF \
  -DWITH_IO_WAVEFRONT_OBJ=ON -DWITH_IO_STL=ON -DWITH_PYTHON_INSTALL=OFF \
  -DPYTHON_VERSION=3.13 -DOpenColorIO_ROOT=/opt/ocio
ninja -C build
./build/bin/blender
```

The system Python needs NumPy for the CAM workspace (`python3.13 -m pip install numpy`).
