"""AML detection rules package (owned by Karthik Rajeev — BR-02 to BR-07)."""

from src.rules.dormant_activity import detect_dormant_activity
from src.rules.kyc_expiry import detect_expired_kyc
from src.rules.pep import detect_pep
from src.rules.rapid_movement import detect_rapid_movement
from src.rules.structuring import detect_structuring
from src.rules.velocity import detect_velocity

__all__ = [
    "detect_dormant_activity",
    "detect_expired_kyc",
    "detect_pep",
    "detect_rapid_movement",
    "detect_structuring",
    "detect_velocity",
]
