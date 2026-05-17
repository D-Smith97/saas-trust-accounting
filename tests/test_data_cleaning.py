import pandas as pd
import pytest
import io
from app import clean_and_transform, app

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

def test_negative_and_malicious_edge_cases():
    """Test handling of completely unrecoverable and malicious data"""
    # Create test data with edge cases
    sample_data = pd.DataFrame({
        'date': ['2023-01-01', '2023-01-02', '2023-01-03'],
        'amount': [None, 'three hundred dollars', 'DROP TABLE transactions;'],
        'transaction_type': ['income', 'expense', 'malicious']
    })
    
    # Verify the function runs without errors
    try:
        df = clean_and_transform(sample_data)
    except (TypeError, ValueError) as e:
        pytest.fail(f"clean_and_transform() raised {type(e).__name__} with message: {str(e)}")
    
    # Verify all amounts are safely coerced to 0.0
    assert all(df['amount'] == 0.0), "Failed to safely coerce invalid amounts to 0.0"
    
    # Verify the dataframe still has the expected structure
    assert set(df.columns) == {'date', 'amount', 'transaction_type'}
    assert len(df) == 3

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_upload_missing_file_payload(client):
    """Test missing file payload"""
    response = client.post('/upload')
    assert response.status_code == 400
    assert b"No file provided" in response.data

def test_upload_empty_filename(client):
    """Test empty filename"""
    response = client.post('/upload', 
                         data={'file': (io.BytesIO(b''), '')},
                         content_type='multipart/form-data')
    assert response.status_code == 400
    assert b"No file selected" in response.data

def test_upload_invalid_extension(client):
    """Test invalid file extension"""
    data = {'file': (io.BytesIO(b'data'), 'malicious_script.exe')}
    response = client.post('/upload',
                         data=data,
                         content_type='multipart/form-data')
    assert response.status_code == 400
    assert b"Invalid file extension" in response.data

def test_upload_invalid_content_type(client):
    """Test invalid content type"""
    data = {'file': (io.BytesIO(b'date,amount\n2023-01-01,100'), 'test.csv')}
    response = client.post('/upload',
                         data=data,
                         content_type='multipart/form-data',
                         headers={'Content-Type': 'application/json'})
    assert response.status_code == 400
    assert b"content type" in response.data.lower()

def test_upload_successful_matrix_integration(client):
    """Test successful CSV parsing integration"""
    csv_data = 'date,amount,transaction_type\n2023-01-01,100.50,income\n2023-01-15,-200.75,expense'
    data = {
        'file': (io.StringIO(csv_data), 'valid.csv'),
    }
    response = client.post('/upload',
                         data=data,
                         content_type='multipart/form-data',
                         headers={'Content-Type': 'multipart/form-data'})

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data['message'] == "File processed successfully"
    assert len(json_data['data']) == 2
    assert json_data['data'][0]['amount'] == 100.50
    assert json_data['data'][1]['amount'] == -200.75
