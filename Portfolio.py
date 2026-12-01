"""Portfolio tracker - console utility using the csv module.

* Enter ticker, buy price and share quantity for each holding.
* Shows invested capital, current market value and % gain/loss per holding.
* Every time a summary is produced it is appended to 'portfolio_summary.csv'.

Price lookup order for each ticker:
  1. Live price via yfinance (only if installed:  pip install yfinance)
  2. Built-in SAMPLE_PRICES (illustrative numbers, NOT live market data)
  3. You type the current price manually

Optional: save the S&P 500 dataset as 'constituents.csv' next to this script.
It contains tickers/company names/sectors only (no prices); it is used to
validate tickers and show company names.
"""

import csv
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONSTITUENTS_FILE = os.path.join(BASE_DIR, "constituents.csv")
SUMMARY_FILE = os.path.join(BASE_DIR, "portfolio_summary.csv")

SUMMARY_HEADER = [
    "Timestamp", "Ticker", "Company", "Shares", "Buy Price", "Current Price",
    "Price Source", "Invested", "Market Value", "Gain/Loss", "Gain/Loss %",
]

# Illustrative placeholder prices so the program works offline.
SAMPLE_PRICES = {
    "AAPL": 190.00, "MSFT": 410.00, "GOOGL": 150.00, "AMZN": 180.00,
    "NVDA": 120.00, "TSLA": 240.00, "META": 480.00, "JPM": 195.00,
    "KO": 60.00, "DIS": 100.00,
}


# ---------- data sources ----------
def load_constituents(path=CONSTITUENTS_FILE):
    """Return {symbol: company name} from the S&P 500 CSV, or {} if missing."""
    companies = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                symbol = (row.get("Symbol") or "").strip().upper()
                name = row.get("Security") or row.get("Name") or ""
                if symbol:
                    companies[symbol] = name.strip()
    except OSError:
        pass
    return companies


def fetch_price(ticker):
    """Return (price, source) or (None, None) if no automatic price exists."""
    try:
        import yfinance as yf  # optional dependency
        price = yf.Ticker(ticker.replace(".", "-")).fast_info["last_price"]
        if price and price > 0:
            return float(price), "yfinance"
    except Exception:
        pass
    if ticker in SAMPLE_PRICES:
        return SAMPLE_PRICES[ticker], "sample"
    return None, None


# ---------- input helpers ----------
def ask_positive_number(prompt):
    while True:
        raw = input(prompt).strip().replace(",", "")
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        print("  Please enter a number greater than 0.")


def ask_yes_no(prompt):
    return input(prompt).strip().lower() in ("y", "yes")


# ---------- portfolio operations ----------
def add_position(portfolio, companies):
    ticker = input("Ticker symbol: ").strip().upper()
    if not ticker or not ticker.replace(".", "").replace("-", "").isalnum():
        print("  Invalid ticker.")
        return
    if companies and ticker not in companies:
        if not ask_yes_no(f"  '{ticker}' is not in the S&P 500 list. Add anyway? (y/n): "):
            return

    buy_price = ask_positive_number("Buy price per share: ")
    shares = ask_positive_number("Number of shares: ")

    if ticker in portfolio:  # merge into one position using average cost
        old = portfolio[ticker]
        total_shares = old["shares"] + shares
        old["buy_price"] = (old["shares"] * old["buy_price"] + shares * buy_price) / total_shares
        old["shares"] = total_shares
        print(f"  Updated {ticker}: {total_shares:g} shares, avg cost ${old['buy_price']:.2f}")
    else:
        portfolio[ticker] = {"buy_price": buy_price, "shares": shares}
        print(f"  Added {ticker}: {shares:g} shares @ ${buy_price:.2f}")


def remove_position(portfolio):
    ticker = input("Ticker to remove: ").strip().upper()
    if portfolio.pop(ticker, None) is None:
        print("  Ticker not in portfolio.")
    else:
        print(f"  Removed {ticker}.")


def build_rows(portfolio, companies, price_cache):
    """Compute one result dict per holding (fetching/asking for prices)."""
    rows = []
    for ticker, pos in portfolio.items():
        if ticker not in price_cache:
            price, source = fetch_price(ticker)
            if price is None:
                print(f"No automatic price for {ticker}.")
                price, source = ask_positive_number(f"  Enter current price for {ticker}: "), "manual"
            price_cache[ticker] = (price, source)
        price, source = price_cache[ticker]

        invested = pos["shares"] * pos["buy_price"]
        value = pos["shares"] * price
        gain = value - invested
        rows.append({
            "Ticker": ticker,
            "Company": companies.get(ticker, ""),
            "Shares": pos["shares"],
            "Buy Price": pos["buy_price"],
            "Current Price": price,
            "Price Source": source,
            "Invested": invested,
            "Market Value": value,
            "Gain/Loss": gain,
            "Gain/Loss %": gain / invested * 100,
        })
    return rows


def totals_of(rows):
    invested = sum(r["Invested"] for r in rows)
    value = sum(r["Market Value"] for r in rows)
    gain = value - invested
    return invested, value, gain, (gain / invested * 100 if invested else 0.0)


def print_summary(rows):
    print(f"\n{'Ticker':<7}{'Shares':>9}{'Buy':>10}{'Now':>10}"
          f"{'Invested':>13}{'Value':>13}{'Gain/Loss':>12}{'%':>9}  Src")
    print("-" * 92)
    for r in rows:
        print(f"{r['Ticker']:<7}{r['Shares']:>9g}{r['Buy Price']:>10.2f}{r['Current Price']:>10.2f}"
              f"{r['Invested']:>13,.2f}{r['Market Value']:>13,.2f}"
              f"{r['Gain/Loss']:>+12,.2f}{r['Gain/Loss %']:>+8.2f}%  {r['Price Source']}")
    invested, value, gain, pct = totals_of(rows)
    print("-" * 92)
    print(f"{'TOTAL':<7}{'':>9}{'':>10}{'':>10}{invested:>13,.2f}{value:>13,.2f}"
          f"{gain:>+12,.2f}{pct:>+8.2f}%")
    if any(r["Price Source"] == "sample" for r in rows):
        print("Note: 'sample' prices are illustrative placeholders, not live data.")


def log_summary(rows, path=SUMMARY_FILE):
    """Append a timestamped snapshot (one row per holding + a TOTAL row) to CSV."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(SUMMARY_HEADER)
        for r in rows:
            writer.writerow([
                stamp, r["Ticker"], r["Company"], f"{r['Shares']:g}",
                f"{r['Buy Price']:.2f}", f"{r['Current Price']:.2f}", r["Price Source"],
                f"{r['Invested']:.2f}", f"{r['Market Value']:.2f}",
                f"{r['Gain/Loss']:.2f}", f"{r['Gain/Loss %']:.2f}",
            ])
        invested, value, gain, pct = totals_of(rows)
        writer.writerow([stamp, "TOTAL", "", "", "", "", "",
                         f"{invested:.2f}", f"{value:.2f}", f"{gain:.2f}", f"{pct:.2f}"])
    print(f"Summary logged to {os.path.basename(path)}")


# ---------- main loop ----------
def main():
    companies = load_constituents()
    portfolio = {}      # {ticker: {"buy_price": float, "shares": float}}
    price_cache = {}    # {ticker: (price, source)}

    print("=== PORTFOLIO TRACKER ===")
    if not companies:
        print("(constituents.csv not found - ticker validation is off)")

    menu = "\n1) Add holding  2) Remove holding  3) View & log summary  4) Quit\nChoice: "
    try:
        while True:
            choice = input(menu).strip()
            if choice == "1":
                add_position(portfolio, companies)
            elif choice == "2":
                remove_position(portfolio)
            elif choice == "3":
                if not portfolio:
                    print("  Portfolio is empty - add a holding first.")
                    continue
                if ask_yes_no("Refresh prices? (y/n): "):
                    price_cache.clear()
                rows = build_rows(portfolio, companies, price_cache)
                print_summary(rows)
                log_summary(rows)
            elif choice == "4":
                break
            else:
                print("  Please choose 1-4.")
    except (KeyboardInterrupt, EOFError):
        print()
    print("Goodbye!")


if __name__ == "__main__":
    main()