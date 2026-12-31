cmake_minimum_required(VERSION 3.22)
project(softbotpy_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(softbotpy_core SHARED src/fast_core.cpp)
target_include_directories(softbotpy_core PUBLIC include)
if(MSVC)
  target_compile_options(softbotpy_core PRIVATE /O2 /arch:AVX2)
else()
  target_compile_options(softbotpy_core PRIVATE -O3 -march=native -fno-exceptions -fno-rtti)
endif()
