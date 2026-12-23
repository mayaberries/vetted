from enum import Enum
from typing import Dict

from app.models.core import CoreModel


class OverallStatus(str, Enum):
    ok = "ok"
    unavailable = "unavailable"


class CheckStatus(str, Enum):
    ok = "ok"
    unreachable = "unreachable"


class Liveness(CoreModel):
    status: OverallStatus = OverallStatus.ok


class Readiness(CoreModel):
    status: OverallStatus
    checks: Dict[str, CheckStatus]
