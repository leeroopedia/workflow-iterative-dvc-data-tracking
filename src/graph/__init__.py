"""Step 2: Validate Dependency Graph — ensure no conflicts in the DAG."""

from .validator import validate_graph, GraphValidationError

__all__ = ["validate_graph", "GraphValidationError"]
