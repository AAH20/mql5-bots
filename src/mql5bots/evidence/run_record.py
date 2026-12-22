"""The run-record schema for a reproducible benchmark result."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..core import ConfigError


@dataclass(frozen=True)
class RunRecord:
    schema_version: str
    run_id: str
    status: str
    claim_kind: str
    provenance: Any
    workload: Dict[str, Any]
    platform: Dict[str, Any]
    measurement: Dict[str, Any]
    metrics: Dict[str, Optional[float]]
    limitations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        """JSON-serialisable. None stays None -- never coerced to 0."""
        prov = self.provenance
        if hasattr(prov, "__dict__"):
            prov = dict(prov.__dict__)
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "status": self.status,
            "claim_kind": self.claim_kind,
            "provenance": prov,
            "workload": dict(self.workload),
            "platform": dict(self.platform),
            "measurement": dict(self.measurement),
            "metrics": dict(self.metrics),
            "limitations": list(self.limitations),
        }

    def validate(self) -> "RunRecord":
        if not self.schema_version:
            raise ConfigError("schema_version is required")
        for name in self.metrics:
            if name is None:
                raise ConfigError("metric names must not be None")
        if self.claim_kind == "measured" and not self.limitations:
            raise ConfigError("a measured run record must declare its limitations")
        return self
