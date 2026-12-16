"""SHAP explanations, driver-family grouping and plain-language narratives."""

from foodguard_ml.explain.shap_explain import (
    explanation_record,
    families,
    family_drivers,
    feature_phrase,
    global_importance,
    grouped,
    narrative,
    risk_word,
    top_features,
)

__all__ = [
    "explanation_record",
    "families",
    "family_drivers",
    "feature_phrase",
    "global_importance",
    "grouped",
    "narrative",
    "risk_word",
    "top_features",
]
