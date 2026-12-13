"""Terminology Core reference implementation (Python, standard library only).

The language-neutral contract lives in docs/contracts and test-vectors/;
this package is one implementation of it.
"""

from .compat import compare
from .errors import DictionaryError, Diagnostic, TerminologyError
from .registry import Registry, audit_record

__version__ = "0.1.0"
CONTRACT_VERSION = "terminology-core/1"

__all__ = ["Registry", "audit_record", "compare", "TerminologyError", "DictionaryError",
           "Diagnostic", "__version__", "CONTRACT_VERSION"]
