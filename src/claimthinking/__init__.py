"""Claimthinking — Local-First Epistemic Research Workbench."""

from .graph import ResearchVault, load_vault
from .linter import lint_vault

__version__ = "0.1.0"
__all__ = ["ResearchVault", "load_vault", "lint_vault", "__version__"]
