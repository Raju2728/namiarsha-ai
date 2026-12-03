from dataclasses import dataclass

from PySide6.QtNetwork import QHostAddress, QNetworkAddressEntry, QNetworkInterface

from namiarsha.network_evidence import NetworkEvidence, summarize_interfaces

_Flags = QNetworkInterface.InterfaceFlag
_ACTIVE = _Flags.IsUp | _Flags.IsRunning


@dataclass
class _Adapter:
    state: QNetworkInterface.InterfaceFlag
    addresses: tuple[str, ...] = ()

    def flags(self) -> QNetworkInterface.InterfaceFlag:
        return self.state

    def addressEntries(self) -> list[QNetworkAddressEntry]:
        entries: list[QNetworkAddressEntry] = []
        for address in self.addresses:
            entry = QNetworkAddressEntry()
            entry.setIp(QHostAddress(address))
            entries.append(entry)
        return entries


def test_enumeration_failure_is_distinct_from_only_loopback() -> None:
    assert summarize_interfaces([]) is None
    loopback = _Adapter(_ACTIVE | _Flags.IsLoopBack, ("127.0.0.1", "::1"))
    assert summarize_interfaces([loopback]) == NetworkEvidence(0, 0, 0)


def test_counts_each_operational_interface_once_without_retaining_addresses() -> None:
    evidence = summarize_interfaces(
        [
            _Adapter(_ACTIVE, ("10.0.0.2", "fd00::7")),
            _Adapter(_ACTIVE, ("fd00::8",)),
            _Adapter(_ACTIVE, ("169.254.0.8", "fe80::9", "127.0.0.2", "ff02::1")),
            _Adapter(_ACTIVE, ("0.0.0.0", "::", "255.255.255.255")),
            _Adapter(_Flags.IsUp, ("192.168.0.8",)),
            _Adapter(_Flags.IsRunning, ("192.168.0.9",)),
        ]
    )
    assert evidence == NetworkEvidence(6, 4, 2)
