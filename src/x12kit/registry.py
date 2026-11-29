"""Plugin registry.

Three kinds of plugin:

* transaction sets: build and read one X12 set, such as 850 or 856
* control-number stores
* transports: send and receive interchanges, such as AS2 or SFTP

Register in code with the decorators, or ship a package that declares an
entry point in one of these groups:

    [project.entry-points."x12kit.sets"]
    "860" = "my_pkg.po_change:PurchaseOrderChange"

    [project.entry-points."x12kit.stores"]
    redis = "my_pkg.stores:RedisStore"

    [project.entry-points."x12kit.transports"]
    sftp = "my_pkg.sftp:SFTPTransport"
"""
from __future__ import annotations

import sys
from importlib import metadata


def entry_points(group: str):
    if sys.version_info >= (3, 10):
        return metadata.entry_points(group=group)
    return metadata.entry_points().get(group, [])  # Python 3.9
from typing import Any, Callable, TypeVar

from .errors import PluginError

GROUPS = {"sets": "x12kit.sets", "stores": "x12kit.stores", "transports": "x12kit.transports"}
T = TypeVar("T")


class Registry:
    def __init__(self) -> None:
        self._items: dict[str, dict[str, Any]] = {k: {} for k in GROUPS}
        self._loaded = False

    def register(self, kind: str, name: str, obj: Any, *, replace: bool = False) -> Any:
        if kind not in GROUPS:
            raise PluginError(f"Unknown plugin kind {kind!r}")
        if name in self._items[kind] and not replace and self._items[kind][name] is not obj:
            raise PluginError(f"{kind} plugin {name!r} is already registered")
        self._items[kind][name] = obj
        return obj

    def load_entry_points(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        for kind, group in GROUPS.items():
            for ep in entry_points(group=group):
                try:
                    self.register(kind, ep.name, ep.load())
                except PluginError:
                    raise
                except Exception as exc:  # a broken plugin should say which one
                    raise PluginError(f"Could not load {group} plugin {ep.name!r}: {exc}") from exc

    def get(self, kind: str, name: str) -> Any:
        self.load_entry_points()
        try:
            return self._items[kind][name]
        except KeyError:
            known = ", ".join(sorted(self._items.get(kind, {}))) or "none"
            raise PluginError(f"No {kind} plugin named {name!r}. Known: {known}") from None

    def names(self, kind: str) -> list[str]:
        self.load_entry_points()
        return sorted(self._items[kind])


registry = Registry()


def transaction_set(set_id: str) -> Callable[[T], T]:
    def deco(cls: T) -> T:
        registry.register("sets", set_id, cls)
        return cls
    return deco


def store(name: str) -> Callable[[T], T]:
    def deco(cls: T) -> T:
        registry.register("stores", name, cls)
        return cls
    return deco


def transport(name: str) -> Callable[[T], T]:
    def deco(cls: T) -> T:
        registry.register("transports", name, cls)
        return cls
    return deco
