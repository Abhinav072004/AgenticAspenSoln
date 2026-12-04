from .core import CalculationError, Calculator, run
from .library import CALCULATORS as _CORE
from .workspace import WORKSPACE_CALCULATORS

CALCULATORS = _CORE + WORKSPACE_CALCULATORS
REGISTRY = {c.id: c for c in CALCULATORS}
assert len(REGISTRY) == len(CALCULATORS), "duplicate calculator id"

__all__ = ["CALCULATORS", "REGISTRY", "CalculationError", "Calculator", "run"]
