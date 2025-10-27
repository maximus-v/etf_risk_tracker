import pandas as pd
import yfinance as yf
from collections import defaultdict

def resolve_symbol_from_isin(candidate: str):
    """
    Try to resolve an ISIN to the ticker symbol that yfinance understands.
    If candidate already works as a ticker (i.e. info contains 'symbol'), return it.
    Otherwise try to read info(symbol) from yfinance.Ticker(candidate).
    If all fails, return candidate (we'll still try).
    """
    candidate = candidate.strip()
    # Try direct Ticker lookup (yfinance sometimes resolves ISIN -> symbol)
    try:
        t = yf.Ticker(candidate)
        info = getattr(t, "info", None) or {}
        # If `symbol` exists in info, use it, else try the candidate itself
        symbol = info.get("symbol")
        if symbol:
            return symbol
    except Exception:
        pass

    # As a fallback, assume candidate is already a ticker/symbol
    return candidate

def fetch_fund_holdings(symbol):
    """Fetch fund holdings for a given ISIN using yfinance."""
    try:
        t = yf.Ticker(symbol)
        # funds_data is an object with attributes like top_holdings, equity_holdings, sector_weightings...
        funds = getattr(t, "funds_data", None)
        if funds is None:
            # Some older yfinance versions use different internals; try constructing via yf.data.YfData
            try:
                # This uses internal API; may not be necessary on most versions
                data = yf.data.YfData()
                funds_obj = yf.scrapers.funds.FundsData(data, symbol)
                df = None
                for attr in ("top_holdings", "equity_holdings"):
                    df = getattr(funds_obj, attr, None)
                    if df is not None:
                        return df
            except Exception:
                pass
            return None

        # Prefer top_holdings then equity_holdings
        for attr in ("top_holdings", "equity_holdings"):
            df = getattr(funds, attr, None)
            if isinstance(df, pd.DataFrame) and not df.empty:
                return df

        return None
    except Exception as e:
        # show nothing noisy in production; return None so fallback can run
        return None

def aggregate_weighted_holdings(input_csv, output_csv):
    """
    Read ISINs and invested amounts from CSV, fetch holdings, and create weighted aggregate.
    
    Expected CSV format:
    ISIN,amount
    IE00B4L5Y983,10000
    IE00B3RBWM25,5000
    """
    # Read input CSV
    df_funds = pd.read_csv(input_csv)
    
    # Validate columns
    if 'ISIN' not in df_funds.columns or 'amount' not in df_funds.columns:
        raise ValueError("CSV must contain 'ISIN' and 'amount' columns")
    
    # Calculate weights from invested amounts
    total_amount = df_funds['amount'].sum()
    df_funds['normalized_weight'] = df_funds['amount'] / total_amount
    
    print(f"Processing {len(df_funds)} funds...")
    print("-" * 60)
    
    # Dictionary to store aggregated holdings
    aggregated_holdings = defaultdict(float)
    holdings_details = defaultdict(lambda: {'symbol': '', 'name': ''})
    
    # Process each fund
    for idx, row in df_funds.iterrows():
        isin = row['ISIN']
        fund_weight = row['normalized_weight']
        
        print(f"\nProcessing: {isin} (weight: {fund_weight:.2%})")

        symbol = resolve_symbol_from_isin(isin)
        holdings = fetch_fund_holdings(symbol)
        
        if holdings is None:
            continue
        
        # Iterate through holdings
        for holding_idx, holding in holdings.iterrows():
            # Extract holding information
            symbol = holding.get('symbol', holding_idx)
            holding_weight = holding.get('Holding Percent', 0)
            
            # Calculate weighted contribution
            weighted_contribution = holding_weight * fund_weight
            
            # Aggregate
            aggregated_holdings[symbol] += weighted_contribution
            
            # Store details (symbol and name)
            if not holdings_details[symbol]['name']:
                holdings_details[symbol]['symbol'] = symbol
                holdings_details[symbol]['name'] = holding.get('Name', '')
        
        print(f"  Found {len(holdings)} holdings")
    
    # Create final DataFrame
    final_holdings = []
    for symbol, weight in aggregated_holdings.items():
        final_holdings.append({
            'symbol': holdings_details[symbol]['symbol'],
            'name': holdings_details[symbol]['name'],
            'weighted_percent': weight
        })
    
    df_final = pd.DataFrame(final_holdings)
    
    # Sort by weighted percentage (descending)
    df_final = df_final.sort_values('weighted_percent', ascending=False)
    df_final = df_final.reset_index(drop=True)
    
    # Save to CSV
    df_final.to_csv(output_csv, index=False)
    
    print("\n" + "=" * 60)
    print(f"✓ Aggregation complete!")
    print(f"✓ Total unique holdings: {len(df_final)}")
    print(f"✓ Total weight: {df_final['weighted_percent'].sum():.2%}")
    print(f"✓ Results saved to: {output_csv}")
    print("=" * 60)
    
    # Display top 10 holdings
    print("\nTop 10 holdings:")
    print(df_final.head(10).to_string(index=False))
    
    return df_final

if __name__ == "__main__":
    # Example usage
    input_file = "funds_input.csv"
    output_file = "aggregated_holdings.csv"
    
    try:
        result = aggregate_weighted_holdings(input_file, output_file)
    except FileNotFoundError:
        print(f"Error: Could not find {input_file}")
        print("\nPlease create a CSV file with the following format:")
        print("ISIN,amount")
        print("IE00B4L5Y983,1000")
        print("IE00B3RBWM25,1000")
    except Exception as e:
        print(f"Error: {e}")