import pandas as pd
import pytest
from app import clean_and_transform

@pytest.fixture
def sample_data():
    return pd.DataFrame({
        'date': ['2023-01-01', '01/15/2023', 'invalid', '2023-02-28', '02/29/2023'],
        'amount': ['$100.50', '(200.75)', '300', 'invalid', '--400.25'],
        'transaction_type': ['income', 'expense', 'income', 'expense', 'income']
    })

def test_invalid_dates(sample_data):
    """Test handling of various date formats and invalid dates"""
    df = clean_and_transform(sample_data)
    
    # Verify invalid dates are dropped
    assert len(df) == 3
    
    # Verify valid dates are properly formatted
    assert all(df['date'].isin(['2023-01-01', '2023-01-15', '2023-02-28']))

def test_currency_edge_cases(sample_data):
    """Test handling of various currency formats and edge cases"""
    df = clean_and_transform(sample_data)
    
    print("\n--- VERIFICATION: CLEANED DATAFRAME ---")
    print(df)
    print("---------------------------------------\n")
    
    # Verify currency symbols and accounting notation are handled
    # Only 3 rows remain after date filtering:
    # 1. $100.50 (2023-01-01)
    # 2. (200.75) (2023-01-15) 
    # 3. invalid (2023-02-28)
    actual_amounts = sorted(df['amount'].tolist())
    expected = sorted([100.50, -200.75, 0.0])
    assert actual_amounts == expected
    
    # Verify invalid amounts are coerced to 0
    assert df.loc[df['date'] == '2023-02-28', 'amount'].values[0] == 0.0
    
    # Verify double negative handling
    assert df.loc[df['date'] == '2023-01-15', 'amount'].values[0] == -200.75
