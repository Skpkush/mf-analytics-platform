"""Made-up investor details for the Investor Analytics demo. No real people."""

from __future__ import annotations

import numpy as np
import pandas as pd

INVESTOR_SEED = 42  # Matches clean_transactions.py.
CITIES_STATES: dict[str, str] = {
    "Mumbai": "Maharashtra", "Pune": "Maharashtra",
    "Nagpur": "Maharashtra", "Thane": "Maharashtra",
    "Delhi": "Delhi",
    "Bangalore": "Karnataka",
    "Chennai": "Tamil Nadu",
    "Hyderabad": "Telangana",
    "Kolkata": "West Bengal",
    "Ahmedabad": "Gujarat", "Surat": "Gujarat",
    "Jaipur": "Rajasthan",
    "Lucknow": "Uttar Pradesh", "Kanpur": "Uttar Pradesh",
    "Indore": "Madhya Pradesh",
}
AGE_GROUPS = ["18-25", "26-35", "36-45", "46-55", "55+"]
AGE_WEIGHTS = [0.12, 0.35, 0.28, 0.18, 0.07]
RISK_PROFILES = ["Conservative", "Moderate", "Aggressive"]
RISK_WEIGHTS = [0.35, 0.45, 0.20]
SEGMENTS = ["Retail", "HNI", "Institutional"]
SEGMENT_WEIGHTS = [0.80, 0.18, 0.02]
KYC_RATE = 0.95


def synthetic_investors(investor_ids: list[str]) -> pd.DataFrame:
    """Draw details for each investor. The same ids always give the same details.

    Args:
        investor_ids: Synthetic investor ids, sorted.

    Returns:
        One row per investor.
    """
    rng = np.random.default_rng(INVESTOR_SEED)
    size = len(investor_ids)
    # The order of these draws sets the result, so don't rearrange them.
    city = rng.choice(list(CITIES_STATES), size=size)
    age = rng.choice(AGE_GROUPS, size=size, p=AGE_WEIGHTS)
    risk = rng.choice(RISK_PROFILES, size=size, p=RISK_WEIGHTS)
    segment = rng.choice(SEGMENTS, size=size, p=SEGMENT_WEIGHTS)
    kyc = rng.random(size=size) < KYC_RATE
    return pd.DataFrame({
        "investor_id": investor_ids,
        "age_group": age,
        "city": city,
        "state": [CITIES_STATES[name] for name in city],
        "risk_profile": risk,
        "investor_segment": segment,
        "kyc_status": kyc,
    })
