"""Watch-mode support: observe project files and re-run affected suites."""

from gd_tools.watch.dep_graph import (
    DependencyGraph,
    build_dependency_graph,
    normalize_res_path,
)

__all__ = [
    "DependencyGraph",
    "build_dependency_graph",
    "normalize_res_path",
]
