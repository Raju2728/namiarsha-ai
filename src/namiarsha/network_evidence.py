"""Aggregate local network-interface metadata without sending traffic."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from PySide6.QtNetwork import QNetworkAddressEntry, QNetworkInterface


class _Interface(Protocol):
    def flags(self) -> QNetworkInterface.InterfaceFlag: ...

    def addressEntries(self) -> list[QNetworkAddressEntry]: ...


@dataclass(frozen=True, slots=True)
class NetworkEvidence:
    interfaces: int
    operational: int
    with_unicast: int


def summarize_interfaces(interfaces: Sequence[_Interface]) -> NetworkEvidence | None:
    # Qt returns an empty list when it cannot enumerate interfaces.
    if not interfaces:
        return None
    flags = QNetworkInterface.InterfaceFlag
    active = flags.IsUp | flags.IsRunning
    total = operational = with_unicast = 0
    for interface in interfaces:
        state = interface.flags()
        if state & flags.IsLoopBack:
            continue
        total += 1
        if state & active != active:
            continue
        operational += 1
        # Qt global scope includes ordinary private IPv4 and unique-local IPv6 addresses.
        if any(entry.ip().isGlobal() for entry in interface.addressEntries()):
            with_unicast += 1
    return NetworkEvidence(total, operational, with_unicast)


def read_local_network() -> NetworkEvidence | None:
    return summarize_interfaces(QNetworkInterface.allInterfaces())
