"""Static package version for gd-tools.

Kept in a tiny module so importing :mod:`gd_tools` never calls
``importlib.metadata`` (which is slow and can fail in editable installs).
Commitizen updates this value via ``[tool.commitizen].version_files``.
"""

__version__ = "1.0.0"
