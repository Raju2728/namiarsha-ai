"""Summarize what independently sampled diagnostic evidence supports."""

from namiarsha.network_evidence import NetworkEvidence
from namiarsha.system_events import Coverage, EventEvidence
from namiarsha.system_metrics import ResourceSnapshot

_GIB = 1024**3


def assess_evidence(
    events: EventEvidence | None,
    network: NetworkEvidence | None,
    resources: ResourceSnapshot | None,
) -> tuple[str, ...]:
    observations: list[str] = []
    if events is None or events.coverage is Coverage.UNAVAILABLE:
        observations.append("Event evidence is missing. Refresh to check recent System events.")
    elif events.coverage in (Coverage.CAPPED, Coverage.PARTIAL):
        observations.append(
            "The event count is a lower bound. Review Windows Event Viewer for detail."
        )
    elif events.count:
        observations.append(
            "The System log contains matching events. Review Event Viewer for detail."
        )
    else:
        observations.append("The System log had zero matching events in the sampled window.")

    if network is None:
        observations.append("Local adapter evidence is missing.")
    elif not network.operational:
        observations.append("The snapshot found zero operational non-loopback interfaces.")
    elif not network.with_unicast:
        observations.append(
            "The snapshot found zero operational interfaces with an eligible unicast address."
        )
    else:
        observations.append(
            "The snapshot found local address configuration. Reachability is untested."
        )

    if resources is None:
        observations.append("Open System and refresh to add CPU, memory, and storage readings.")
    else:
        observations.append(_resource_observation(resources))
    observations.append("These separately collected readings leave the cause undetermined.")
    return tuple(observations)


def _resource_observation(snapshot: ResourceSnapshot) -> str:
    timestamp = snapshot.sampled_at.strftime("%b %d, %H:%M:%S %Z").strip()
    cpu = "CPU unavailable"
    if snapshot.cpu_percent is not None:
        scope = " (primary processor group)" if snapshot.primary_group_only else ""
        cpu = f"CPU {snapshot.cpu_percent:.1f}%{scope}"
    memory = "memory unavailable"
    if snapshot.memory is not None:
        memory = f"memory {_gib(snapshot.memory.available_bytes)} available"
    storage = "storage unavailable"
    if snapshot.storage is not None:
        storage = f"Windows volume {_gib(snapshot.storage.available_bytes)} free"
    return f"System snapshot ({timestamp}): {cpu}, {memory}, {storage}."


def _gib(byte_count: int) -> str:
    if byte_count == 0:
        return "0 bytes"
    if byte_count < _GIB / 100:
        return "under 0.01 GiB"
    return f"{byte_count / _GIB:.2f} GiB"
