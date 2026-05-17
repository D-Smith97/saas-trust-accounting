import io
import os
import pandas as pd
from flask import Flask, jsonify, request
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Configuration
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB size guardrail
ALLOWED_EXTENSIONS = {'csv'}

@app.route('/api/health', methods=['GET'])
def health_check():
    """Basic health check endpoint"""
    return jsonify({"status": "healthy"})

def allowed_file(filename):
    """Validate file extension"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def clean_and_transform(df):
    """Defensive accounting data normalization pipeline"""
    # 1. Column Normalization: Clean and strip headers
    df.columns = df.columns.str.strip().str.lower()
    
    # 2. Mixed Date Standardization
    if 'date' in df.columns:
        # Cast to string, strip spaces, and parse variant formats cleanly
        date_series = df['date'].astype(str).str.strip()
        df['date'] = pd.to_datetime(date_series, format='mixed', errors='coerce')
        # Drop rows with entirely corrupted date strings
        df = df.dropna(subset=['date']).copy()
        df['date'] = df['date'].dt.strftime('%Y-%m-%d')
    
    # 3. Currency & Financial Float Math Normalization
    if 'amount' in df.columns:
        # Turn series to string and strip spaces
        amt_str = df['amount'].astype(str).str.strip()
        # Strip currency signs, commas, and whitespace
        # Enhanced currency handling
        # First clean strings then convert to numeric
        amt_str = amt_str.str.replace(r'[^\d\.\-\(\)]', '', regex=True)  # Remove all non-numeric chars except .-()
        amt_str = amt_str.str.replace(r'\(([\d.]+)\)', r'-\1', regex=True)  # Convert accounting notation
        amt_str = amt_str.str.replace(r'--', '-')  # Prevent double negatives   
        
        # Convert values to numeric - preserve plain numbers
        df['amount'] = pd.to_numeric(amt_str, errors='coerce')
        
        # Only fill NA for truly invalid strings, not plain numbers
        df['amount'] = df['amount'].where(df['amount'].notna(), 
                                        pd.to_numeric(amt_str.str.replace(r'[^\d\.]', '', regex=True), 
                                                    errors='coerce'))
    
    # 4. Handle Missing Values in Descriptive Columns
    for col in ['property_address', 'transaction_type', 'notes']:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().fillna('Unclassified')
            
    return df

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """File upload ingestion and text parsing endpoint"""
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    
    if not allowed_file(file.filename):
        return jsonify({"error": "Invalid file type. Only CSV files are allowed"}), 400
    
    try:
        # Ingest file directly into memory using stream bytes
        file_stream = io.StringIO(file.stream.read().decode('utf-8'))
        df = pd.read_csv(file_stream)
        
        # Validate required columns after loading file
        REQUIRED_COLUMNS = ['date', 'amount']
        if not all(col in df.columns for col in REQUIRED_COLUMNS):
            return jsonify({"error": f"Missing required columns. Needed: {REQUIRED_COLUMNS}"}), 400
        df = pd.read_csv(file_stream)
        
        # Run defensive data transformation pipeline
        df = clean_and_transform(df)
        
        # Initialize calculations
        total_income = 0.0
        total_expenses = 0.0
        
        # Categorize financial rows dynamically based on transaction type matrix
        if 'transaction_type' in df.columns and 'amount' in df.columns:
            tx_type = df['transaction_type'].str.strip().str.lower()
            
            # More robust transaction filtering
            income_mask = tx_type.isin(['income','revenue','sales']) | tx_type.str.contains('income')
            expense_mask = tx_type.isin(['expense','cost','payment']) | tx_type.str.contains('expense')
            
            total_income = df[income_mask & (df['amount'] > 0)]['amount'].sum()
            expense_rows = df[expense_mask & (df['amount'] < 0)]['amount']
            total_expenses = abs(expense_rows.sum())
        
        return jsonify({
            "message": "CSV parsed successfully",
            "rows_processed": len(df),
            "total_income": float(total_income),
            "total_expenses": float(total_expenses)
        }), 200
    
    except Exception as e:
        return jsonify({"error": f"Data Engine Error: {str(e)}"}), 500

if __name__ == '__main__':
    app.run(port=int(os.getenv('PORT', 5001)))
