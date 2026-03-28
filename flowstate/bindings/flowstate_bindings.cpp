// flowstate_bindings.cpp
// pybind11 module exposing the C++ engine to Python

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <pybind11/numpy.h>

#include "../cpp_render/include/scene.hpp"
#include "../cpp_render/include/camera.hpp"
#include "../cpp_interaction/include/physics.hpp"
#include "../cpp_interaction/include/picking.hpp"

namespace py = pybind11;
using namespace flowstate;

PYBIND11_MODULE(flowstate_engine, m) {
    m.doc() = "FlowState OS – C++ engine (scene, camera, physics, picking)";

    // ── Vec2 ────────────────────────────────────────────────────────────────
    py::class_<Vec2>(m, "Vec2")
        .def(py::init<>())
        .def(py::init<float, float>(), py::arg("x"), py::arg("y"))
        .def_readwrite("x", &Vec2::x)
        .def_readwrite("y", &Vec2::y)
        .def("__repr__", [](const Vec2& v){
            return "Vec2(" + std::to_string(v.x) + ", " + std::to_string(v.y) + ")";
        });

    // ── Vec3 ────────────────────────────────────────────────────────────────
    py::class_<Vec3>(m, "Vec3")
        .def(py::init<>())
        .def(py::init<float, float, float>(), py::arg("x"), py::arg("y"), py::arg("z"))
        .def_readwrite("x", &Vec3::x)
        .def_readwrite("y", &Vec3::y)
        .def_readwrite("z", &Vec3::z)
        .def("__repr__", [](const Vec3& v){
            return "Vec3(" + std::to_string(v.x) + ", " +
                   std::to_string(v.y) + ", " + std::to_string(v.z) + ")";
        });

    // ── Color ────────────────────────────────────────────────────────────────
    py::class_<Color>(m, "Color")
        .def(py::init<>())
        .def(py::init<float,float,float,float>(),
             py::arg("r"), py::arg("g"), py::arg("b"), py::arg("a") = 1.0f)
        .def_readwrite("r", &Color::r)
        .def_readwrite("g", &Color::g)
        .def_readwrite("b", &Color::b)
        .def_readwrite("a", &Color::a);

    // ── NodeType ─────────────────────────────────────────────────────────────
    py::enum_<NodeType>(m, "NodeType")
        .value("Generic", NodeType::Generic)
        .value("App",     NodeType::App)
        .value("Task",    NodeType::Task)
        .value("Session", NodeType::Session)
        .value("Step",    NodeType::Step)
        .export_values();

    // ── Node (read-only view from Python) ────────────────────────────────────
    py::class_<Node>(m, "Node")
        .def_readonly("id",           &Node::id)
        .def_readonly("type",         &Node::type)
        .def_readonly("position",     &Node::position)
        .def_readonly("size",         &Node::size)
        .def_readonly("color",        &Node::color)
        .def_readonly("label",        &Node::label)
        .def_readonly("currentScale", &Node::currentScale)
        .def_readonly("alpha",        &Node::alpha)
        .def_readonly("glow",         &Node::glow)
        .def_readonly("focused",      &Node::focused)
        .def_readonly("visible",      &Node::visible)
        .def_readonly("connections",  &Node::connections)
        .def("__repr__", [](const Node& n){
            return "<Node id='" + n.id + "' label='" + n.label + "'>";
        });

    // ── Scene ────────────────────────────────────────────────────────────────
    py::class_<Scene>(m, "Scene")
        .def(py::init<>())
        .def("add_node", &Scene::addNode,
             py::arg("x"), py::arg("y"), py::arg("z"),
             py::arg("w"), py::arg("h"),
             py::arg("label") = "",
             py::arg("type")  = 0,
             "Add a node; returns its string id")
        .def("remove_node",       &Scene::removeNode)
        .def("set_node_position", &Scene::setNodePosition)
        .def("set_node_size",     &Scene::setNodeSize)
        .def("set_node_color",    &Scene::setNodeColor)
        .def("set_node_label",    &Scene::setNodeLabel)
        .def("set_node_focused",  &Scene::setNodeFocused)
        .def("set_node_glow",     &Scene::setNodeGlow)
        .def("add_edge",          &Scene::addEdge)
        .def("remove_edge",       &Scene::removeEdge)
        .def("update",            &Scene::update, py::arg("dt"))
        .def("get_all_nodes",     &Scene::getAllNodes,
             py::return_value_policy::reference_internal)
        .def("get_visible_nodes", &Scene::getVisibleNodes,
             py::arg("cam_x"), py::arg("cam_y"), py::arg("zoom"),
             py::arg("vp_w"),  py::arg("vp_h"),
             py::return_value_policy::reference_internal)
        .def("get_node", py::overload_cast<const std::string&>(&Scene::getNode),
             py::return_value_policy::reference_internal)
        .def("node_count", &Scene::nodeCount)
        .def("clear",      &Scene::clear);

    // ── Camera ───────────────────────────────────────────────────────────────
    py::class_<Camera>(m, "Camera")
        .def(py::init<>())
        .def("set_target_position", &Camera::setTargetPosition)
        .def("set_target_zoom",     &Camera::setTargetZoom)
        .def("snap_position",       &Camera::snapPosition)
        .def("snap_zoom",           &Camera::snapZoom)
        .def("set_viewport",        &Camera::setViewport)
        .def("update",              &Camera::update, py::arg("dt"))
        .def("get_x",               &Camera::getX)
        .def("get_y",               &Camera::getY)
        .def("get_zoom",            &Camera::getZoom)
        .def("get_vp_w",            &Camera::getVpW)
        .def("get_vp_h",            &Camera::getVpH)
        .def("get_matrix",          [](const Camera& c) {
                auto mat = c.getMatrix();
                return py::array_t<float>({16}, mat.data());
             }, "Returns a 16-element float32 array (column-major 4x4 matrix)")
        .def("screen_to_world",     &Camera::screenToWorld)
        .def("world_to_ndc",        &Camera::worldToNDC)
        .def("is_moving",           &Camera::isMoving)
        .def_readwrite("min_zoom",  &Camera::minZoom)
        .def_readwrite("max_zoom",  &Camera::maxZoom);

    // ── PhysicsBody ──────────────────────────────────────────────────────────
    py::class_<PhysicsBody>(m, "PhysicsBody")
        .def(py::init<>())
        .def(py::init<float,float>(), py::arg("x"), py::arg("y"))
        .def_readwrite("position",       &PhysicsBody::position)
        .def_readwrite("target_position",&PhysicsBody::targetPosition)
        .def_readwrite("velocity",       &PhysicsBody::velocity)
        .def_readwrite("damping",        &PhysicsBody::damping)
        .def_readwrite("spring_k",       &PhysicsBody::springK)
        .def_readwrite("spring_damp",    &PhysicsBody::springDamp)
        .def_readwrite("dragging",       &PhysicsBody::dragging)
        .def_readwrite("snapping",       &PhysicsBody::snapping)
        .def("apply_impulse",            &PhysicsBody::applyImpulse)
        .def("update",                   &PhysicsBody::update)
        .def("is_settled",               &PhysicsBody::isSettled,
             py::arg("eps") = 0.5f);

    // ── PhysicsWorld ─────────────────────────────────────────────────────────
    py::class_<PhysicsWorld>(m, "PhysicsWorld")
        .def(py::init<>())
        .def("add_body",         &PhysicsWorld::addBody)
        .def("remove_body",      &PhysicsWorld::removeBody)
        .def("set_target",       &PhysicsWorld::setTarget,
             py::arg("id"), py::arg("x"), py::arg("y"), py::arg("snap") = true)
        .def("apply_impulse",    &PhysicsWorld::applyImpulse)
        .def("set_dragging",     &PhysicsWorld::setDragging)
        .def("set_position",     &PhysicsWorld::setPosition)
        .def("update",           &PhysicsWorld::update, py::arg("dt"))
        .def("get_position",     &PhysicsWorld::getPosition)
        .def("get_velocity",     &PhysicsWorld::getVelocity)
        .def("has",              &PhysicsWorld::has)
        .def("add_scroll_impulse", &PhysicsWorld::addScrollImpulse)
        .def("get_scroll_offset",  &PhysicsWorld::getScrollOffset)
        .def("update_scroll",      &PhysicsWorld::updateScroll);

    // ── HitResult ────────────────────────────────────────────────────────────
    py::class_<HitResult>(m, "HitResult")
        .def_readonly("node_id",   &HitResult::nodeId)
        .def_readonly("local_pos", &HitResult::localPos)
        .def_readonly("depth",     &HitResult::depth)
        .def("__repr__", [](const HitResult& h){
            return "<HitResult node='" + h.nodeId + "' z=" +
                   std::to_string(h.depth) + ">";
        });

    // ── Picker ───────────────────────────────────────────────────────────────
    py::class_<Picker>(m, "Picker")
        .def(py::init<>())
        .def("pick", [](const Picker& p,
                        float sx, float sy,
                        const Camera& cam,
                        const Scene& scene) -> py::object
             {
                 auto result = p.pick(sx, sy, cam, scene);
                 if (result.has_value())
                     return py::cast(*result);
                 return py::none();
             },
             py::arg("screen_x"), py::arg("screen_y"),
             py::arg("camera"),   py::arg("scene"),
             "Returns HitResult or None")
        .def("test_node", &Picker::testNode);

    // ── Matrix helpers ───────────────────────────────────────────────────────
    m.def("mat4_identity", []() {
        auto m = mat4Identity();
        return py::array_t<float>({16}, m.data());
    });
    m.def("mat4_ortho", [](float l, float r, float b, float t, float n, float f) {
        auto m = mat4Ortho(l, r, b, t, n, f);
        return py::array_t<float>({16}, m.data());
    });
}
