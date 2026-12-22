# Upstox private market data workspace

This public repository contains the website source, a credential template, and a downloader for your own Upstox account's daily OHLC data. It contains no real credentials or market prices. Generated market data and credentials must remain on your own computer.

## Credentials

1. Copy `.env.example` to `.env` on your own computer.
2. Add the values from Upstox Developer Apps to `.env`:
   - `UPSTOX_API_KEY` and `UPSTOX_API_SECRET` are for your OAuth app.
   - `UPSTOX_ANALYTICS_TOKEN` is the market-data token. If unavailable, use an `UPSTOX_ACCESS_TOKEN` instead.
   - `ANALYTICS_API_KEY` is reserved for a separate analytics service if you use one.
3. Keep `.env` private. `.gitignore` excludes it. Never upload it to GitHub or paste secrets into chat.

This downloader uses a bearer token for the historical market data API; it does not perform OAuth or use the API secret. Keep API key and API secret only for your future server-side OAuth flow.

## Build the daily OHLC file

Requires Python 3.10+ and no third-party packages.

```powershell
$env:UPSTOX_ANALYTICS_TOKEN = "your-token"
python fetch_ohlc.py
```

You may instead set `UPSTOX_ACCESS_TOKEN`. To try a small sample first:

```powershell
python fetch_ohlc.py --limit 5
```

The script downloads NSE's current official Nifty 500 constituent CSV and Upstox's complete instrument master, matches only those index constituents, and requests daily candles covering enough calendar time to collect 210 trading sessions. It refreshes `nifty500_constituents.csv` with the current list (symbol, company, industry and Upstox key), then writes up to the latest 210 available sessions for each matched stock to `ohlc_210d.csv`. No other NSE stocks are queried. It reports failures in `fetch_errors.csv`. Running the full scan can take several minutes because it respects Upstox request limits.

The constituent list can change at index reviews. Run the script to refresh it from NSE; the committed starter file is a header only until that first run. If a stock is missing from Upstox's instrument master, it appears in the list with an empty instrument key and is not queried.

## CSV columns

`instrument_key,trading_symbol,name,date,open,high,low,close,volume,open_interest`

The committed OHLC CSV currently contains the header only. Real data and the current constituent list appear after you run the script with your own token and internet access. Do not commit or publish the generated files: keep your token and data private.

## Data-use note

Upstox's API usage policy restricts API market data to your own private use and disallows redistribution. The website reads CSV files locally in your browser; do not upload your generated OHLC file, credentials, or token to this public repository or expose them to other users. Review Upstox's current terms, rate limits, and instrument coverage before using the data.

## Official documentation

- [Upstox authentication](https://upstox.com/developer/api-documentation/authentication/)
- [Upstox instrument files](https://upstox.com/developer/api-documentation/instruments/)
- [Upstox historical candle API v3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)
- [Upstox API usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/)

Personal research only. No orders are placed by this repository.
