"""Validate generated fictional company data without a database connection."""
import argparse
import json
from company_rag.validation import validate_data

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', '--out', dest='data', default='data/company_rag')
    args = parser.parse_args()
    print(json.dumps(validate_data(args.data), ensure_ascii=False, indent=2))
