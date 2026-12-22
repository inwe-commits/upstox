#!/usr/bin/env python3
"""Fetch up to 210 daily NSE Nifty 500 candles per instrument from Upstox API v3."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT
MASTER_URL = "https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz"
NIFTY500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
API_ROOT = "https://api.upstox.com/v3/historical-candle"
FIELDS = ["instrument_key", "trading_symbol", "name", "date", "open", "high", "low", "close", "volume", "open_interest"]


def request_bytes(url: str, token: str | None = None) -> bytes:
    headers = {"Accept": "application/json", "User-Agent": "upstox-private-ohlc-fetcher/1.0"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as response:
        return response.read()


def get_instruments() -> list[dict]:
    raw = gzip.decompress(request_bytes(MASTER_URL))
    items = json.loads(raw.decode("utf-8"))
    return [x for x in items if x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ" and x.get("instrument_key")]


def get_nifty500_symbols() -> list[dict[str, str]]:
    text = request_bytes(NIFTY500_URL).decode("utf-8-sig")
    rows = list(csv.DictReader(text.splitlines()))
    constituents = []
    for row in rows:
        symbol = (row.get("Symbol") or "").strip()
        if symbol:
            constituents.append({"symbol": symbol, "company": (row.get("Company Name") or "").strip(), "industry": (row.get("Industry") or "").strip()})
    if len(constituents) < 450:
        raise RuntimeError(f"NSE constituent list returned only {len(constituents)} symbols; refusing to use an incomplete list")
    return constituents


def fetch_candles(instrument_key: str, to_date: dt.date, from_date: dt.date, token: str) -> list[list]:
    key = urllib.parse.quote(instrument_key, safe="")
    url = f"{API_ROOT}/{key}/days/1/{to_date.isoformat()}/{from_date.isoformat()}"
    payload = json.loads(request_bytes(url, token).decode("utf-8"))
    if payload.get("status") != "success":
        raise RuntimeError(payload.get("errors") or payload.get("message") or "Upstox returned an unsuccessful response")
    return payload.get("data", {}).get("candles", [])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0, help="only process this many Nifty 500 symbols (0 means all current constituents)")
    parser.add_argument("--sessions", type=int, default=210, help="daily trading sessions to keep per stock (default 210)")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between historical requests; default 1.0 to stay conservative on rate limits")
    args = parser.parse_args()
    token = os.getenv("UPSTOX_ANALYTICS_TOKEN") or os.getenv("UPSTOX_ACCESS_TOKEN")
    if not token:
        print("Set UPSTOX_ANALYTICS_TOKEN or UPSTOX_ACCESS_TOKEN in your local environment. Do not put tokens in this script or commit them.", file=sys.stderr)
        return 2
    try:
        constituents = get_nifty500_symbols()
        master = get_instruments()
        by_symbol = {x.get("trading_symbol"): x for x in master}
        instruments = []
        missing = []
        for constituent in constituents:
            inst = by_symbol.get(constituent["symbol"])
            if inst:
                inst["nifty500_company"] = constituent["company"]
                instruments.append(inst)
            else:
                missing.append(constituent["symbol"])
        DATA.mkdir(exist_ok=True)
        with (DATA / "nifty500_constituents.csv").open("w", newline="", encoding="utf-8") as listing:
            writer = csv.DictWriter(listing, fieldnames=["symbol", "company", "industry", "instrument_key"])
            writer.writeheader()
            for constituent in constituents:
                inst = by_symbol.get(constituent["symbol"], {})
                writer.writerow({**constituent, "instrument_key": inst.get("instrument_key", "")})
        if missing:
            print("NSE constituents absent from Upstox instrument master: " + ", ".join(missing), file=sys.stderr)
    except Exception as exc:
        print(f"Could not download the NSE Nifty 500 list or Upstox instrument master: {exc}", file=sys.stderr)
        return 1
    if args.limit > 0:
        instruments = instruments[:args.limit]
    if args.sessions < 1:
        print("--sessions must be at least 1", file=sys.stderr)
        return 2
    today = dt.date.today()
    start = today - dt.timedelta(days=max(365, args.sessions * 2))
    DATA.mkdir(exist_ok=True)
    output = DATA / "ohlc_210d.csv"
    errors_path = DATA / "fetch_errors.csv"
    successful = 0
    failed = 0
    with output.open("w", newline="", encoding="utf-8") as csvfile, errors_path.open("w", newline="", encoding="utf-8") as errfile:
        writer = csv.DictWriter(csvfile, fieldnames=FIELDS)
        writer.writeheader()
        error_writer = csv.writer(errfile)
        error_writer.writerow(["instrument_key", "trading_symbol", "error"])
        total = len(instruments)
        for index, inst in enumerate(instruments, 1):
            key = inst["instrument_key"]
            symbol = inst.get("trading_symbol", "")
            try:
                candles = fetch_candles(key, today, start, token)
                candles = sorted(candles, key=lambda c: c[0])[-args.sessions:]
                for candle in candles:
                    if len(candle) < 6:
                        continue
                    stamp, open_, high, low, close, volume, *rest = candle
                    writer.writerow({
                        "instrument_key": key,
                        "trading_symbol": symbol,
                "name": inst.get("nifty500_company") or inst.get("name", ""),
                        "date": str(stamp)[:10],
                        "open": open_, "high": high, "low": low, "close": close,
                        "volume": volume,
                        "open_interest": rest[0] if rest else "",
                    })
                successful += 1
            except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError, KeyError) as exc:
                failed += 1
                error_writer.writerow([key, symbol, str(exc).replace("\n", " ")])
            if index % 25 == 0 or index == total:
                print(f"Processed {index}/{total} NSE equities; successful={successful}, failed={failed}")
            if index < total and args.delay > 0:
                time.sleep(args.delay)
    print(f"Wrote {output} for {successful} instruments; failures are listed in {errors_path}.")
    print("Keep both files private. Upstox market data must not be redistributed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
