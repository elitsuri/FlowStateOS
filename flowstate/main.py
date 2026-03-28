#!/usr/bin/env python3
"""
FlowState OS – Entry Point

Bootstraps:
  1. C++ engine (flowstate_engine pybind11 module)
  2. Python flow engine (FlowBuilder, ActionTracker, FlowLogic)
  3. PySide6 application + main window

Usage:
  cd flowstate
  python main.py [--no-demo]
"""

import argparse
import logging
import os
import sys
from pathlib import Path

# ── Path setup ────────────────────────────────────────────────────────────────
FLOWSTATE_DIR = Path(__file__).parent
sys.path.insert(0, str(FLOWSTATE_DIR))

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("flowstate.main")

# ── Qt high-DPI + OpenGL format (MUST be set before QApplication) ─────────────
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING",   "1")
# Use software render fallback if no GPU is available (CI / headless)
os.environ.setdefault("QT_XCB_NO_MITSHM", "1")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore    import Qt
from gui.main_window   import FlowMainWindow, _make_gl_format
from PySide6.QtOpenGLWidgets import QOpenGLWidget


def _import_engine():
    """
    Import the compiled C++ pybind11 extension.
    Falls back to a pure-Python shim if the .so hasn't been built yet.
    """
    try:
        import flowstate_engine as eng
        log.info("C++ engine loaded: flowstate_engine")
        return eng
    except ImportError:
        log.warning("C++ engine not found – running with Python shim. "
                    "Build it with:  cd flowstate && python setup.py build_ext --inplace")
        from _engine_shim import make_shim
        return make_shim()


def _build_shim_if_needed():
    """Write a minimal Python shim so the app can run without the .so."""
    shim_path = FLOWSTATE_DIR / "_engine_shim.py"
    if shim_path.exists():
        return
    log.info("Writing Python engine shim → %s", shim_path)
    shim_path.write_text(_SHIM_SOURCE)


# ────────────────────────────────────────────────────────────────────────────
# Pure-Python shim (mirrors the C++ API for fallback / headless testing)
# ────────────────────────────────────────────────────────────────────────────
_SHIM_SOURCE = '''"""
Pure-Python shim that mirrors the flowstate_engine C++ module API.
Used when the .so has not been compiled yet.
"""
import math
import uuid

class Vec2:
    def __init__(self, x=0.0, y=0.0): self.x=x; self.y=y
    def __repr__(self): return f"Vec2({self.x},{self.y})"

class Vec3:
    def __init__(self, x=0.0, y=0.0, z=0.0): self.x=x; self.y=y; self.z=z

class Color:
    def __init__(self, r=1,g=1,b=1,a=1): self.r=r;self.g=g;self.b=b;self.a=a

class NodeType:
    Generic=0; App=1; Task=2; Session=3; Step=4

_NODE_COLORS = {
    1: Color(0.18,0.45,0.90,0.85),
    2: Color(0.20,0.80,0.55,0.85),
    3: Color(0.70,0.25,0.90,0.85),
    4: Color(0.95,0.55,0.10,0.85),
    0: Color(0.30,0.35,0.45,0.85),
}

class Node:
    def __init__(self, id,x,y,z,w,h,label,typ):
        self.id=id; self.position=Vec3(x,y,z); self.size=Vec2(w,h)
        self.color=_NODE_COLORS.get(typ,_NODE_COLORS[0])
        self.label=label; self.type=typ
        self.currentScale=1.0; self.targetScale=1.0
        self.alpha=1.0; self.targetAlpha=1.0
        self.glow=0.0; self.targetGlow=0.0
        self.focused=False; self.visible=True
        self.connections=[]
    def __repr__(self): return f"<Node id={self.id!r} label={self.label!r}>"

class Scene:
    def __init__(self): self._nodes={}; self._order=[]; self._nxt=1
    def add_node(self,x,y,z,w,h,label="",type=0):
        nid=f"node_{self._nxt}"; self._nxt+=1
        self._nodes[nid]=Node(nid,x,y,z,w,h,label,type)
        self._order.append(nid); return nid
    def remove_node(self,id):
        self._nodes.pop(id,None)
        if id in self._order: self._order.remove(id)
    def set_node_position(self,id,x,y,z):
        n=self._nodes.get(id)
        if n: n.position=Vec3(x,y,z)
    def set_node_size(self,id,w,h):
        n=self._nodes.get(id)
        if n: n.size=Vec2(w,h)
    def set_node_color(self,id,r,g,b,a):
        n=self._nodes.get(id)
        if n: n.color=Color(r,g,b,a)
    def set_node_label(self,id,l):
        n=self._nodes.get(id)
        if n: n.label=l
    def set_node_focused(self,id,focused):
        for nid,n in self._nodes.items():
            is_f=(nid==id)and focused
            n.focused=is_f; n.targetGlow=1.2 if is_f else 0.0
            n.targetScale=1.06 if is_f else 1.0
            n.targetAlpha=1.0 if (not focused or is_f) else 0.55
    def set_node_glow(self,id,g):
        n=self._nodes.get(id)
        if n: n.targetGlow=g
    def add_edge(self,f,t):
        n=self._nodes.get(f)
        if n and t not in n.connections: n.connections.append(t)
    def remove_edge(self,f,t):
        n=self._nodes.get(f)
        if n and t in n.connections: n.connections.remove(t)
    def update(self,dt):
        k=15.0
        for n in self._nodes.values():
            n.currentScale+=(n.targetScale-n.currentScale)*k*dt
            n.alpha+=(n.targetAlpha-n.alpha)*k*dt
            n.glow+=(n.targetGlow-n.glow)*k*dt
    def get_all_nodes(self):
        return [self._nodes[i] for i in self._order if i in self._nodes]
    def get_visible_nodes(self,cx,cy,zoom,vpw,vph):
        hw=vpw*0.5/zoom+200; hh=vph*0.5/zoom+200
        ns=[n for n in self.get_all_nodes()
            if n.visible and abs(n.position.x-cx)<hw+n.size.x
            and abs(n.position.y-cy)<hh+n.size.y]
        ns.sort(key=lambda n:n.position.z); return ns
    def get_node(self,id): return self._nodes.get(id)
    def node_count(self): return len(self._nodes)
    def clear(self): self._nodes.clear(); self._order.clear(); self._nxt=1

import numpy as np, math
class Camera:
    def __init__(self):
        self.x=0.0;self.y=0.0;self._tx=0.0;self._ty=0.0
        self.zoom=1.0;self._tz=1.0
        self.vp_w=1280.0;self.vp_h=720.0
        self.min_zoom=0.1;self.max_zoom=5.0
        self._vx=0.0;self._vy=0.0;self._vz=0.0
    def set_target_position(self,x,y): self._tx=x;self._ty=y
    def set_target_zoom(self,z): self._tz=max(self.min_zoom,min(self.max_zoom,z))
    def snap_position(self,x,y): self.x=self._tx=x;self.y=self._ty=y;self._vx=self._vy=0.0
    def snap_zoom(self,z): self.zoom=self._tz=z;self._vz=0.0
    def set_viewport(self,w,h): self.vp_w=w;self.vp_h=h
    def update(self,dt):
        k=15.0;d=0.85
        self._vx+=(self._tx-self.x)*k*dt;self.x+=self._vx*dt;self._vx*=d
        self._vy+=(self._ty-self.y)*k*dt;self.y+=self._vy*dt;self._vy*=d
        self._vz+=(self._tz-self.zoom)*k*dt;self.zoom+=self._vz*dt;self._vz*=d
    def get_x(self): return self.x
    def get_y(self): return self.y
    def get_zoom(self): return self.zoom
    def get_vp_w(self): return self.vp_w
    def get_vp_h(self): return self.vp_h
    def get_matrix(self):
        z=self.zoom; hw=self.vp_w*0.5/z; hh=self.vp_h*0.5/z
        l=self.x-hw;r=self.x+hw;b=self.y-hh;t=self.y+hh
        near,far=-1000.0,1000.0
        m=np.zeros(16,dtype=np.float32)
        m[0]=2.0/(r-l);m[5]=2.0/(t-b);m[10]=-2.0/(far-near)
        m[12]=-(r+l)/(r-l);m[13]=-(t+b)/(t-b)
        m[14]=-(far+near)/(far-near);m[15]=1.0
        return m
    def screen_to_world(self,sx,sy):
        ndc_x=(sx/self.vp_w)*2.0-1.0
        ndc_y=1.0-(sy/self.vp_h)*2.0
        return Vec2(self.x+ndc_x*self.vp_w*0.5/self.zoom,
                    self.y+ndc_y*self.vp_h*0.5/self.zoom)
    def world_to_ndc(self,wx,wy):
        return Vec2((wx-self.x)*self.zoom/(self.vp_w*0.5),
                    (wy-self.y)*self.zoom/(self.vp_h*0.5))
    def is_moving(self): return abs(self._tx-self.x)>0.5 or abs(self._tz-self.zoom)>0.001

class PhysicsBody:
    def __init__(self,x=0,y=0):
        self.position=Vec2(x,y);self.target_position=Vec2(x,y)
        self.velocity=Vec2();self.damping=0.88;self.spring_k=180.0
        self.spring_damp=26.0;self.mass=1.0;self.dragging=False;self.snapping=False
    def apply_impulse(self,ix,iy): self.velocity.x+=ix/self.mass;self.velocity.y+=iy/self.mass
    def update(self,dt):
        if self.dragging: return
        if self.snapping:
            dx=self.target_position.x-self.position.x
            dy=self.target_position.y-self.position.y
            self.velocity.x+=(dx*self.spring_k-self.velocity.x*self.spring_damp)*dt
            self.velocity.y+=(dy*self.spring_k-self.velocity.y*self.spring_damp)*dt
        else:
            self.velocity.x*=self.damping;self.velocity.y*=self.damping
        self.position.x+=self.velocity.x*dt;self.position.y+=self.velocity.y*dt
    def is_settled(self,eps=0.5):
        dx=self.target_position.x-self.position.x
        dy=self.target_position.y-self.position.y
        return (dx*dx+dy*dy)<eps*eps

class PhysicsWorld:
    def __init__(self): self._bodies={}; self._sv=Vec2(); self._so=Vec2(); self._sd=0.90
    def add_body(self,id,x,y): self._bodies[id]=PhysicsBody(x,y)
    def remove_body(self,id): self._bodies.pop(id,None)
    def set_target(self,id,x,y,snap=True):
        b=self._bodies.get(id)
        if b: b.target_position=Vec2(x,y);b.snapping=snap
    def apply_impulse(self,id,ix,iy):
        b=self._bodies.get(id)
        if b: b.apply_impulse(ix,iy)
    def set_dragging(self,id,d):
        b=self._bodies.get(id)
        if b: b.dragging=d; b.snapping=False if not d else b.snapping
    def set_position(self,id,x,y):
        b=self._bodies.get(id)
        if b: b.position=Vec2(x,y);b.target_position=Vec2(x,y)
    def update(self,dt):
        for b in self._bodies.values(): b.update(dt)
        self._so.x+=self._sv.x*dt;self._so.y+=self._sv.y*dt
        self._sv.x*=self._sd;self._sv.y*=self._sd
    def get_position(self,id):
        b=self._bodies.get(id); return b.position if b else Vec2()
    def get_velocity(self,id):
        b=self._bodies.get(id); return b.velocity if b else Vec2()
    def has(self,id): return id in self._bodies
    def add_scroll_impulse(self,ix,iy): self._sv.x+=ix;self._sv.y+=iy
    def get_scroll_offset(self): return self._so
    def update_scroll(self,dt): pass

class HitResult:
    def __init__(self,node_id,local_pos,depth):
        self.node_id=node_id;self.local_pos=local_pos;self.depth=depth

class Picker:
    def test_node(self,node,wx,wy):
        hw=node.size.x*0.5*node.currentScale;hh=node.size.y*0.5*node.currentScale
        cx=node.position.x;cy=node.position.y
        return (wx>=cx-hw and wx<=cx+hw and wy>=cy-hh and wy<=cy+hh)
    def pick(self,sx,sy,camera,scene):
        world=camera.screen_to_world(sx,sy)
        best=None;bestZ=-1e30
        for n in scene.get_all_nodes():
            if not n.visible or n.alpha<0.01: continue
            if self.test_node(n,world.x,world.y):
                if n.position.z>bestZ:
                    bestZ=n.position.z;best=n
        if not best: return None
        return HitResult(best.id,
                         Vec2((world.x-best.position.x)/best.size.x+0.5,
                              (world.y-best.position.y)/best.size.y+0.5),
                         best.position.z)

def make_shim():
    import types
    m=types.ModuleType("flowstate_engine")
    m.Vec2=Vec2;m.Vec3=Vec3;m.Color=Color;m.Node=Node
    m.NodeType=NodeType;m.Scene=Scene;m.Camera=Camera
    m.PhysicsBody=PhysicsBody;m.PhysicsWorld=PhysicsWorld
    m.HitResult=HitResult;m.Picker=Picker
    return m
'''


# ─────────────────────────────────────────────────────────────────────────────
# Bootstrap
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="FlowState OS")
    parser.add_argument("--no-demo", action="store_true",
                        help="Don't seed the demo flow scenario on startup")
    parser.add_argument("--debug",   action="store_true",
                        help="Enable debug logging")
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    # Write shim if needed (allows running before compiling C++)
    _build_shim_if_needed()

    # ── Qt application ───────────────────────────────────────────────────
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("FlowState OS")
    app.setOrganizationName("FlowState")
    app.setStyle("Fusion")

    # Set OpenGL format globally before any widget is created
    from PySide6.QtGui import QSurfaceFormat
    QSurfaceFormat.setDefaultFormat(_make_gl_format())

    # ── Engine objects ───────────────────────────────────────────────────
    eng = _import_engine()

    scene    = eng.Scene()
    camera   = eng.Camera()
    physics  = eng.PhysicsWorld()
    picker   = eng.Picker()

    # ── Python logic layer ───────────────────────────────────────────────
    from python_engine.flow_builder import FlowBuilder
    from python_engine.tracker      import ActionTracker
    from python_engine.logic        import FlowLogic

    flow    = FlowBuilder()
    tracker = ActionTracker(flow_builder=flow)
    logic   = FlowLogic(
        scene    = scene,
        camera   = camera,
        physics  = physics,
        picker   = picker,
        flow_builder = flow,
        tracker      = tracker,
    )

    # ── Camera defaults ──────────────────────────────────────────────────
    camera.min_zoom = 0.08
    camera.max_zoom = 6.0
    camera.snap_zoom(0.7)

    # ── Main window ──────────────────────────────────────────────────────
    window = FlowMainWindow(logic)
    window.show()

    # ── Seed demo (post-show so GL context is ready) ─────────────────────
    if not args.no_demo:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(300, logic.seed_demo)

    log.info("FlowState OS started. Press Space for command palette.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
