# FlowState OS – Build & Run Guide

## Quick Start

```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Build the C++ engine
cd flowstate
python setup.py build_ext --inplace

# 3. Run
python main.py
```

## Architecture

```
flowstate/
├── cpp_render/              # C++ Layer 1: Rendering engine
│   ├── include/
│   │   ├── scene.hpp        # Scene graph, Node struct
│   │   └── camera.hpp       # Spring-physics camera
│   ├── src/
│   │   ├── scene.cpp
│   │   └── camera.cpp
│   └── shaders/             # GLSL shaders (loaded at runtime)
│       ├── node.vert/frag   # Glassmorphism node rendering
│       ├── connector.vert/frag  # Animated Bezier connectors
│       └── background.vert/frag # Infinite grid background
│
├── cpp_interaction/         # C++ Layer 2: Interaction engine
│   ├── include/
│   │   ├── physics.hpp      # Spring/inertia physics bodies
│   │   └── picking.hpp      # Mouse hit detection
│   └── src/
│       ├── physics.cpp
│       └── picking.cpp
│
├── bindings/
│   └── flowstate_bindings.cpp  # pybind11 Python bindings
│
├── python_engine/           # Python Layer 3: Flow engine
│   ├── renderer.py          # PyOpenGL GPU rendering
│   ├── shaders.py           # Inline GLSL fallbacks
│   ├── flow_builder.py      # Dynamic flow graph (networkx)
│   ├── tracker.py           # Action tracker + undo stack
│   └── logic.py             # Orchestration + demo seed
│
├── gui/                     # Python Layer 4: PySide6 UI
│   ├── main_window.py       # QOpenGLWidget main window
│   ├── command_palette.py   # Floating command palette (EN+HE)
│   └── overlay.py           # HUD overlay (stats, breadcrumbs)
│
├── main.py                  # Entry point
├── setup.py                 # C++ extension build
└── CMakeLists.txt           # CMake alternative build
```

## Controls

| Key / Action       | Function                          |
|--------------------|-----------------------------------|
| `Space` / `Ctrl+P` | Open command palette              |
| `F`                | Fit / center all nodes            |
| `Scroll`           | Pan canvas                        |
| `Ctrl+Scroll`      | Zoom                              |
| `Click`            | Focus node                        |
| `Drag (node)`      | Move node with inertia            |
| `Drag (canvas)`    | Pan camera                        |
| `Double-click`     | Center on node / fit view         |
| `H`                | Toggle HUD overlay                |
| `Ctrl+Z`           | Undo                              |
| `Ctrl+Shift+Z`     | Redo                              |
| `Ctrl+R`           | Reset demo flow                   |
| `+` / `-`          | Zoom in / out                     |

## Command Palette (English + Hebrew)

| Command            | Hebrew                |
|--------------------|-----------------------|
| open browser       | פתח דפדפן             |
| open terminal      | פתח טרמינל            |
| open code editor   | פתח עורך קוד          |
| new task <name>    | משימה חדשה <שם>       |
| center / fit       | מרכז תצוגה            |
| zoom in            | הגדל                  |
| zoom out           | הקטן                  |
| clear              | נקה                   |

## Performance

- **Target**: 60 FPS @ 1080p
- **Rendering**: OpenGL 3.3 Core Profile
- **Nodes**: Scalable to 1000+ (frustum culling)
- **Physics**: Spring-damper simulation at 60Hz
- **Shaders**: GLSL 330 — glassmorphism, SDF rounded rects, Bezier connectors

## Alternative CMake Build

```bash
mkdir build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
make -j$(nproc)
cp flowstate_engine*.so ../flowstate/
```
