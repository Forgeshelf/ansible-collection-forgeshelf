"""Make the collection importable under its FQCN without installing it."""

import os
import sys
import types

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

for name, path in (
    ("ansible_collections", None),
    ("ansible_collections.forgeshelf", None),
    ("ansible_collections.forgeshelf.forgeshelf", _root),
    ("ansible_collections.forgeshelf.forgeshelf.plugins", os.path.join(_root, "plugins")),
    (
        "ansible_collections.forgeshelf.forgeshelf.plugins.module_utils",
        os.path.join(_root, "plugins", "module_utils"),
    ),
    (
        "ansible_collections.forgeshelf.forgeshelf.plugins.modules",
        os.path.join(_root, "plugins", "modules"),
    ),
):
    if name not in sys.modules:
        module = types.ModuleType(name)
        module.__path__ = [path] if path else []
        sys.modules[name] = module
