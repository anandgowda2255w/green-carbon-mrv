"""Project-selected methods. Official calculation requires a reviewed implementation."""

from dataclasses import dataclass
from typing import Protocol
from .uncertainty import results


class Method(Protocol):
    id: str
    version: str
    available: bool

    def estimate(self, fields, config) -> dict: ...


@dataclass(frozen=True)
class Simplified:
    id: str = "simplified_ipcc"
    version: str = "educational-1.0"
    available: bool = True

    def estimate(self, fields, config):
        return results(fields, config) | dict(methodology=self.id, version=self.version)


@dataclass(frozen=True)
class JCredit:
    id: str = "jcredit_nakaboshi"
    version: str = "pending-source-review"
    available: bool = False  # becomes True only with a reviewed, page-cited implementation

    def estimate(self, fields, config):
        raise ValueError(
            "Official methodology awaits review of the manually supplied PDF."
        )


METHODS = {method.id: method for method in (Simplified(), JCredit())}
PENDING_MESSAGE = (
    "The J-Credit methodology is not implemented yet: its source PDF has not been "
    "supplied and reviewed. The project keeps its current methodology."
)


def pending(method_id, version):
    """An empty result, so a project on an unavailable method still loads (no estimate)."""
    zero = dict(reduction_tco2e=0.0, low_tco2e=0.0, high_tco2e=0.0)
    return dict(
        fields=[],
        monthly={},
        total=zero,
        varying_factors=[],
        methodology=method_id,
        version=version,
        methodology_pending=True,
    )


def estimate(project, fields, config):
    method = METHODS.get(project["methodology"])
    if method is None or not method.available:
        return pending(project["methodology"], method.version if method else "unknown")
    return method.estimate(fields, config) | dict(methodology_pending=False)
