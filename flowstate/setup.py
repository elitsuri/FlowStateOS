"""
Build script for the flowstate_engine pybind11 C++ extension.

Usage:
    python setup.py build_ext --inplace
"""

import sys
import os
from pathlib import Path
from setuptools import setup, Extension
import pybind11

BASE = Path(__file__).parent

cpp_sources = [
    "cpp_render/src/scene.cpp",
    "cpp_render/src/camera.cpp",
    "cpp_interaction/src/physics.cpp",
    "cpp_interaction/src/picking.cpp",
    "bindings/flowstate_bindings.cpp",
]

include_dirs = [
    pybind11.get_include(),
    str(BASE / "cpp_render" / "include"),
    str(BASE / "cpp_interaction" / "include"),
]

extra_compile_args = [
    "-std=c++17",
    "-O2",
    "-fvisibility=hidden",
    "-Wall",
    "-Wextra",
    "-Wno-unused-parameter",
]

if sys.platform == "darwin":
    extra_compile_args += ["-stdlib=libc++"]

ext = Extension(
    name="flowstate_engine",
    sources=[str(BASE / s) for s in cpp_sources],
    include_dirs=include_dirs,
    extra_compile_args=extra_compile_args,
    language="c++",
)

setup(
    name="flowstate_engine",
    version="1.0.0",
    description="FlowState OS – C++ engine (scene, camera, physics, picking)",
    ext_modules=[ext],
    zip_safe=False,
)
