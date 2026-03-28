cmake_minimum_required(VERSION 3.15)
project(flowstate_engine VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# Find Python + pybind11
find_package(Python3 REQUIRED COMPONENTS Interpreter Development)
find_package(pybind11 CONFIG)

if(NOT pybind11_FOUND)
    # Try to find via pip-installed pybind11
    execute_process(
        COMMAND "${Python3_EXECUTABLE}" -c
            "import pybind11; print(pybind11.get_cmake_dir())"
        OUTPUT_VARIABLE _pybind11_cmake_dir
        OUTPUT_STRIP_TRAILING_WHITESPACE
    )
    set(CMAKE_PREFIX_PATH ${CMAKE_PREFIX_PATH} "${_pybind11_cmake_dir}")
    find_package(pybind11 CONFIG REQUIRED)
endif()

set(SOURCES
    cpp_render/src/scene.cpp
    cpp_render/src/camera.cpp
    cpp_interaction/src/physics.cpp
    cpp_interaction/src/picking.cpp
    bindings/flowstate_bindings.cpp
)

pybind11_add_module(flowstate_engine ${SOURCES})

target_include_directories(flowstate_engine PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/cpp_render/include
    ${CMAKE_CURRENT_SOURCE_DIR}/cpp_interaction/include
)

target_compile_options(flowstate_engine PRIVATE
    $<$<CXX_COMPILER_ID:GNU,Clang>:-O2 -Wall -Wextra -Wno-unused-parameter>
    $<$<CXX_COMPILER_ID:MSVC>:/O2 /W3>
)

install(TARGETS flowstate_engine DESTINATION .)
