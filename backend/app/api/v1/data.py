"""Read endpoints for viewers: reference data, map overview, series, forecasts,
explanations, drivers, models, data status and IKS notes. Heavy responses are cached in
Redis and invalidated whenever forecasts are published or a model is promoted."""

from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app.api.deps import SessionDep, Viewer
from app.core import cache
from app.core.errors import AppError
from app.schemas.data import (
    BasketOut,
    BriefOut,
    ChangesOut,
    CommodityOut,
    CountryOut,
    DataStatusOut,
    DriftOut,
    DriversOut,
    ExplanationOut,
    ExposureOut,
    ForecastsOut,
    IksOut,
    MarketsOut,
    ModelMetricsOut,
    ModelSummary,
    OverviewOut,
    ReplayEpisodeDetail,
    ReplaysOut,
    SeriesOut,
    SummaryOut,
    TrackRecordOut,
)
from app.services import (
    basket,
    changes,
    data_status,
    drift,
    exposure,
    markets,
    models,
    reference,
    replays,
    summary,
    track_record,
)
from app.services import brief as brief_service
from app.services import forecasts as fc
from app.services.common import parse_month

router = APIRouter(tags=["data"])

Iso3 = Annotated[str, Path(pattern=r"^[A-Za-z]{3}$")]
CommodityCode = Annotated[str, Path(pattern=r"^[a-z_]{2,32}$")]
Month = Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}(-\d{2})?$")]
Horizon = Annotated[int, Query(ge=1, le=3)]


async def _cached(
    namespace: str, params: dict[str, Any], producer: Callable[[], Awaitable[Any]]
) -> Any:
    async def dumped() -> Any:
        value = await producer()
        if isinstance(value, list):
            return [v.model_dump(mode="json") for v in value]
        assert isinstance(value, BaseModel)
        return value.model_dump(mode="json")

    return await cache.get_or_set(namespace, params, dumped)


@router.get("/summary", response_model=SummaryOut)
async def public_summary(session: SessionDep) -> Any:
    """Headline numbers for the public landing page; no sign-in needed."""
    return await _cached("summary", {}, lambda: summary.summary(session))


@router.get("/countries", response_model=list[CountryOut])
async def countries(
    user: Viewer, session: SessionDep, with_data: bool = Query(default=False)
) -> Any:
    """Countries with per-commodity coverage; ``with_data`` hides those with no prices."""
    return await _cached(
        "countries", {"with_data": with_data},
        lambda: reference.list_countries(session, with_data),
    )  # fmt: skip


@router.get("/commodities", response_model=list[CommodityOut])
async def commodities(user: Viewer, session: SessionDep) -> Any:
    """The four commodities with coverage stats."""
    return await _cached("commodities", {}, lambda: reference.list_commodities(session))


@router.get("/overview", response_model=OverviewOut)
async def overview(
    user: Viewer,
    session: SessionDep,
    commodity: Annotated[str, Query(pattern=r"^[a-z_]{2,32}$")] = "rice",
    month: Month = None,
    horizon: Horizon = 3,
) -> Any:
    """Map payload: spike probability and projected ALPS band per country."""
    if horizon not in (1, 3):
        raise AppError("invalid_horizon", "Horizon must be 1 or 3", 422)
    origin = parse_month(month)
    return await _cached(
        "overview",
        {"c": commodity, "m": str(origin), "h": horizon},
        lambda: fc.overview(session, commodity, origin, horizon),
    )


@router.get("/series/{iso3}/{commodity}", response_model=SeriesOut)
async def series(
    iso3: Iso3, commodity: CommodityCode, user: Viewer, session: SessionDep, start: Month = None
) -> Any:
    """Monthly price (local currency and USD) with the ALPS band history."""
    begin = parse_month(start)
    return await _cached(
        "series",
        {"i": iso3.upper(), "c": commodity, "s": str(begin)},
        lambda: fc.series(session, iso3, commodity, begin),
    )


@router.get("/forecasts/{iso3}/{commodity}", response_model=ForecastsOut)
async def forecasts(
    iso3: Iso3,
    commodity: CommodityCode,
    user: Viewer,
    session: SessionDep,
    version: Annotated[str | None, Query(max_length=64)] = None,
) -> Any:
    """1- and 3-month forecasts (p10/p50/p90), spike probability, anomaly flag, version."""
    return await _cached(
        "forecasts",
        {"i": iso3.upper(), "c": commodity, "v": version},
        lambda: fc.forecasts(session, iso3, commodity, version),
    )


@router.get("/explanations/{forecast_id}", response_model=ExplanationOut)
async def explanation(
    forecast_id: Annotated[int, Path(ge=1)], user: Viewer, session: SessionDep
) -> Any:
    """SHAP values (detailed and by driver family) and the plain-language narrative."""
    return await _cached(
        "explanation", {"id": forecast_id}, lambda: fc.explanation(session, forecast_id)
    )


@router.get("/drivers/{iso3}", response_model=DriversOut)
async def drivers(
    iso3: Iso3,
    user: Viewer,
    session: SessionDep,
    months: Annotated[int, Query(ge=1, le=240)] = 36,
) -> Any:
    """Driver history (fuel, FX, weather, conflict, international prices) for a country."""
    return await _cached(
        "drivers", {"i": iso3.upper(), "n": months}, lambda: fc.drivers(session, iso3, months)
    )


@router.get("/models", response_model=list[ModelSummary])
async def list_models(user: Viewer, session: SessionDep) -> Any:
    """Model versions with headline hold-out metrics; the active one is flagged."""
    return await _cached("models", {}, lambda: models.list_models(session))


@router.get("/models/drift", response_model=DriftOut)
async def model_drift(user: Viewer, session: SessionDep) -> Any:
    """Data drift: Population Stability Index of each input feature over the last 12
    months against all earlier months, and how often it is missing in each period.
    Trending levels and the calendar are left out."""
    return await _cached("drift", {}, lambda: drift.drift(session))


@router.get("/models/{version}/metrics", response_model=ModelMetricsOut)
async def model_metrics(
    version: Annotated[str, Path(max_length=64)], user: Viewer, session: SessionDep
) -> Any:
    """Full back-test metrics, calibration (reliability) data and global importance."""
    return await _cached(
        "model_metrics", {"v": version}, lambda: models.model_metrics(session, version)
    )


@router.get("/replays", response_model=ReplaysOut)
async def list_replays(
    user: Viewer,
    session: SessionDep,
    iso3: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
    commodity: Annotated[str | None, Query(pattern=r"^[a-z_]{2,32}$")] = None,
    since: Month = None,
) -> Any:
    """Crisis replay: every real Alert/Crisis episode the back-test scored out of sample,
    whether the spike model warned before it, and the known shocks it matches."""
    return await _cached(
        "replays",
        {"iso3": iso3, "commodity": commodity, "since": since},
        lambda: replays.list_replays(session, iso3, commodity, parse_month(since)),
    )


@router.get("/replays/{episode_id}", response_model=ReplayEpisodeDetail)
async def replay_detail(
    episode_id: Annotated[int, Path(ge=1)], user: Viewer, session: SessionDep
) -> Any:
    """One episode month by month: spike probability, ALPS band and price."""
    return await _cached(
        "replay", {"id": episode_id}, lambda: replays.replay_detail(session, episode_id)
    )


@router.get("/basket/{iso3}", response_model=BasketOut)
async def get_basket(
    iso3: Iso3,
    user: Viewer,
    session: SessionDep,
    items: Annotated[
        str,
        Query(
            pattern=r"^[a-z_]{2,32}:\d{1,5}(\.\d{1,3})?(,[a-z_]{2,32}:\d{1,5}(\.\d{1,3})?){0,7}$",
            description="commodity:quantity per month, e.g. rice:30,vegetable_oil:2",
        ),
    ],
) -> Any:
    """Cost of a household's monthly food basket now and 1 and 3 months ahead, with the
    forecast range. The quantities come from the caller; nothing is assumed."""
    return await _cached(
        "basket",
        {"iso3": iso3.upper(), "items": items},
        lambda: basket.basket(session, iso3, items),
    )


@router.get("/markets/{iso3}", response_model=MarketsOut)
async def get_markets(
    iso3: Iso3,
    user: Viewer,
    session: SessionDep,
    commodity: Annotated[str, Query(pattern=r"^[a-z_]{2,32}$")],
) -> Any:
    """Market-level prices for one staple: the spread across markets each month, and each
    market's latest price against the national median, its 3-month change and a price
    projected with the national forecast's median change (markets reporting this month)."""
    return await _cached(
        "markets",
        {"iso3": iso3.upper(), "c": commodity},
        lambda: markets.markets(session, iso3, commodity),
    )


@router.get("/brief/{iso3}", response_model=BriefOut)
async def get_brief(
    iso3: Iso3,
    user: Viewer,
    session: SessionDep,
    lang: Annotated[brief_service.Lang, Query()] = "en",
    format: Annotated[str, Query(pattern=r"^(json|text)$")] = "json",
) -> Any:
    """A plain-text brief of the country's latest forecasts for low-bandwidth use (SMS,
    WhatsApp, radio scripts): price now, median and 80% range at each horizon, spike risk,
    ALPS band, model version and data date. Languages: en, fr, es, bn. ``format=text``
    returns the text alone."""

    async def make() -> BriefOut:
        return BriefOut(**await brief_service.brief(session, iso3, lang))

    out = await _cached("brief", {"iso3": iso3.upper(), "lang": lang}, make)
    if format == "text":
        return PlainTextResponse(out["text"] + "\n")
    return out


@router.get("/exposure", response_model=ExposureOut)
async def get_exposure(
    user: Viewer,
    session: SessionDep,
    horizon: Horizon = 3,
    threshold: Annotated[float, Query(ge=0.05, le=0.95)] = 0.5,
) -> Any:
    """People living in countries where any staple's spike probability is at or above
    the threshold, with the share below the World Bank poverty line (latest WDI values;
    missing values are left out, never estimated)."""
    if horizon not in (1, 3):
        raise AppError("invalid_horizon", "Horizon must be 1 or 3", 422)
    return await _cached(
        "exposure",
        {"horizon": horizon, "threshold": round(threshold, 4)},
        lambda: exposure.exposure(session, horizon, threshold),
    )


@router.get("/track-record", response_model=TrackRecordOut)
async def get_track_record(
    user: Viewer,
    session: SessionDep,
    iso3: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
    commodity: Annotated[str | None, Query(pattern=r"^[a-z_]{2,32}$")] = None,
) -> Any:
    """Every published forecast scored against the price that came in (live record),
    with the same measures from the back-test hold-out next to it."""
    return await _cached(
        "track-record",
        {"iso3": iso3, "commodity": commodity},
        lambda: track_record.track_record(session, iso3, commodity),
    )


@router.get("/changes", response_model=ChangesOut)
async def get_changes(user: Viewer, session: SessionDep) -> Any:
    """What changed this month: forecast changes since the last model update, the biggest
    price moves in the latest month and the global drivers month on month."""
    return await _cached("changes", {}, lambda: changes.changes(session))


@router.get("/data/status", response_model=DataStatusOut)
async def status(user: Viewer, session: SessionDep) -> Any:
    """Ingestion runs, freshness per source and the coverage matrix (not cached)."""
    return await data_status.status(session)


@router.get("/iks/{iso3}", response_model=IksOut)
async def iks(iso3: Iso3, user: Viewer, session: SessionDep) -> Any:
    """Crop calendar and indigenous / local knowledge notes, as context only."""
    return await data_status.iks(session, iso3)
