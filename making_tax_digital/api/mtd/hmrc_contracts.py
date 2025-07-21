from typing import Literal, Optional, TypedDict

class HMRCObligation(TypedDict):
    status: Literal["O", "F"]   # Obligation statuses (O = Open, F = Fulfilled)
    start: str                  # Date string in the format YYYY-MM-DD
    end: str                    # Date string in the format YYYY-MM-DD
    periodKey: str              # The ID code for the period
    due: Optional[str]          # Date string in the format YYYY-MM-DD
    received: Optional[str]     # Date string in the format YYYY-MM-DD

class HMRCObligationResponse(TypedDict):
    obligations: list[HMRCObligation]