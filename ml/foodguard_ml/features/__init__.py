"""Leakage-safe feature builder and the feature registry."""

from foodguard_ml.features.builder import KEY_COLUMNS, build_features
from foodguard_ml.features.registry import (
    FAMILIES,
    FeatureSpec,
    feature_family,
    feature_names,
    feature_specs,
)

__all__ = [
    "FAMILIES",
    "KEY_COLUMNS",
    "FeatureSpec",
    "build_features",
    "feature_family",
    "feature_names",
    "feature_specs",
]
