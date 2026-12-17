"""All ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.db.models.alerts import ActionTrigger, Alert, AlertRule, ForecastFeedback
from app.db.models.data import (
    DriversMonthly,
    FeaturesMonthly,
    IngestionRun,
    PanelMonthly,
    PriceObservation,
)
from app.db.models.ml import (
    Explanation,
    Forecast,
    ForecastArchive,
    ModelVersion,
    ReplayEpisode,
)
from app.db.models.reference import Commodity, Country, IksNote, Market
from app.db.models.users import AuditLog, RefreshToken, User

__all__ = [
    "ActionTrigger",
    "Alert",
    "AlertRule",
    "AuditLog",
    "Commodity",
    "Country",
    "DriversMonthly",
    "Explanation",
    "FeaturesMonthly",
    "Forecast",
    "ForecastFeedback",
    "IksNote",
    "IngestionRun",
    "Market",
    "ModelVersion",
    "PanelMonthly",
    "PriceObservation",
    "RefreshToken",
    "ReplayEpisode",
    "ForecastArchive",
    "User",
]
