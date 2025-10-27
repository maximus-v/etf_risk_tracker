First run `python scrape_companies_weighted.py`. Make sure there is a csv file with the structure `ISIN,amount`.

This generates the aggregated holdings weighted by investment sum.

Then run `python fetch_pe_fcf.py -i aggregated_holdings.csv` to get the company metrics for all holdings.