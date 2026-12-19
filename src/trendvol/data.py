"""Free public data, downloaded on demand and cached as CSV files.

- SPY daily close and adjusted close (dividends reinvested): Yahoo Finance, via the yfinance package.
- 3-month T-bill rate (DTB3): FRED.
- Daily one-month T-bill return and daily regional stock market returns (developed ex-US, Europe,
  Japan, Asia-Pacific ex-Japan, in US dollars): Kenneth R. French data library.

The cache folder is ./data, or the folder named in the TRENDVOL_DATA environment variable.
Requests carry a generic User-Agent and nothing else.
"""
from __future__ import annotations

import io
import os
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

UA = {"User-Agent": "research-client/0.1"}
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FRENCH_BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FRENCH_FILES = {
    "us_factors": "F-F_Research_Data_Factors_daily_CSV.zip",
    "dev_ex_us": "Developed_ex_US_3_Factors_Daily_CSV.zip",
    "europe": "Europe_3_Factors_Daily_CSV.zip",
    "japan": "Japan_3_Factors_Daily_CSV.zip",
    "asia_pac_ex_japan": "Asia_Pacific_ex_Japan_3_Factors_Daily_CSV.zip",
}
REGIONS = ("dev_ex_us", "europe", "japan", "asia_pac_ex_japan")
ENV_VAR = "TRENDVOL_DATA"


def cache_dir() -> Path:
    d = Path(os.environ.get(ENV_VAR, "data"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _is_fresh(path: Path, max_age_hours: float | None) -> bool:
    """A cached file is used if it exists and (when max_age_hours is given) is young enough."""
    if not path.exists():
        return False
    return max_age_hours is None or (time.time() - path.stat().st_mtime) / 3600 < max_age_hours


def _get(url: str, params: dict | None = None, retries: int = 4) -> requests.Response:
    last: object = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"download failed: {url} ({last})")


# ------------------------------------------------------------------------------------ sources
def fred(series: str, max_age_hours: float | None = None) -> pd.Series:
    """A FRED series in its own units (percent for rates); missing days dropped."""
    path = cache_dir() / f"fred_{series}.csv"
    if not _is_fresh(path, max_age_hours):
        df = pd.read_csv(io.StringIO(_get(FRED_URL, {"id": series}).text))
        df.columns = ["date", series]
        df.to_csv(path, index=False)
    df = pd.read_csv(path, parse_dates=["date"], index_col="date")
    return pd.to_numeric(df[series], errors="coerce").dropna()


def _parse_french(text: str) -> pd.DataFrame:
    """First table of a French daily CSV: a header line, then YYYYMMDD rows in percent."""
    lines = text.splitlines()
    rows, header = [], None
    for i, line in enumerate(lines):
        parts = [p.strip() for p in line.split(",")]
        if header is None:
            if len(parts) > 1 and parts[0] == "" and i + 1 < len(lines) and lines[i + 1].strip()[:8].isdigit():
                header = parts[1:]
            continue
        if len(parts[0]) == 8 and parts[0].isdigit():
            rows.append(parts)
        elif rows:
            break
    if header is None or not rows:
        raise RuntimeError("unexpected format in the French data file")
    idx = pd.to_datetime([r[0] for r in rows], format="%Y%m%d")
    vals = np.array([[float(x) for x in r[1:len(header) + 1]] for r in rows]) / 100.0
    df = pd.DataFrame(vals, index=idx, columns=header).replace([-0.9999, -9.99], np.nan)
    df.index.name = "date"
    return df


def french(key: str, max_age_hours: float | None = None) -> pd.DataFrame:
    """A French daily factor file (decimal returns): columns Mkt-RF, SMB, HML, RF."""
    path = cache_dir() / f"french_{key}.csv"
    if not _is_fresh(path, max_age_hours):
        with zipfile.ZipFile(io.BytesIO(_get(FRENCH_BASE + FRENCH_FILES[key]).content)) as z:
            text = z.read(z.namelist()[0]).decode("latin-1")
        _parse_french(text).to_csv(path)
    return pd.read_csv(path, parse_dates=["date"], index_col="date")


def spy(max_age_hours: float | None = None) -> pd.DataFrame:
    """SPY daily close and adjusted close (total return), from 1993."""
    path = cache_dir() / "yahoo_SPY.csv"
    if not _is_fresh(path, max_age_hours):
        import yfinance as yf

        df = yf.download("SPY", start="1993-01-01", auto_adjust=False, actions=False, progress=False,
                         threads=False, multi_level_index=False)
        if df is None or df.empty:
            raise RuntimeError("Yahoo Finance returned no data for SPY")
        out = pd.DataFrame({"close": df["Close"], "adj_close": df["Adj Close"]})
        out.index = pd.DatetimeIndex(out.index).tz_localize(None).normalize()
        out.index.name = "date"
        out.to_csv(path)
    df = pd.read_csv(path, parse_dates=["date"], index_col="date")
    return df[df["close"] > 0]


# ------------------------------------------------------------------------------------ assembly
def rf_daily(end: pd.Timestamp, max_age_hours: float | None = None) -> pd.Series:
    """Daily T-bill return on business days: French RF, extended past its last date with DTB3."""
    rf = french("us_factors", max_age_hours)["RF"]
    dtb3 = fred("DTB3", max_age_hours) / 100.0 / 252.0
    idx = pd.bdate_range(rf.index[0], end)
    out = rf.reindex(idx).fillna(dtb3.reindex(idx).ffill())
    return out.ffill().rename("rf")


def us_market(max_age_hours: float | None = None) -> pd.DataFrame:
    """Daily returns on SPY trading days from 1993: stocks (SPY total return) and rf (T-bill)."""
    s = spy(max_age_hours)["adj_close"].pct_change().dropna()
    rf = rf_daily(s.index[-1], max_age_hours)
    out = pd.DataFrame({"stocks": s, "rf": rf.reindex(s.index).ffill()})
    out.index.name = "date"
    return out


def regional_market(region: str, max_age_hours: float | None = None) -> pd.DataFrame:
    """Daily US-dollar total return of a regional stock market (from July 1990) and the US T-bill."""
    f = french(region, max_age_hours)
    return pd.DataFrame({"stocks": f["Mkt-RF"] + f["RF"], "rf": f["RF"]})
