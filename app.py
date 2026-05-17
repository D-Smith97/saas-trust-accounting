import io
import os
import pandas as pd
from flask import Flask, jsonify, request
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Configuration
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB limit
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
    # A. Column Normalization
    df.columns = [col.strip().lower() for col in df.columns]
    
    # B. Date Standardization
    if 'date' in df.columns:
        df['date'] = pd.to_datetime(df['date'], errors='coerce')
        df = df.dropna(subset=['date'])
        df['date'] = df['date'].dt.strftime('%Y-%m-%d')
    
    # C. Currency & Financial Float Math
    if 'amount' in df.columns:
        # Remove all non-numeric characters except decimal and parentheses
        df['amount'] = df['amount'].astype(str).str.replace(r'[^\d\.\(\)]', '', regex=True)
        # Convert accounting negatives (parentheses) to mathematical negatives
        df['amount'] = df['amount'].replace(r'\(([\d.]+)\)', r'-\1', regex=True)
        # Convert to numeric, coercing errors to NaN
        df['amount'] = pd.to_numeric(df['amount'], errors='coerce')
        # Fill any NaN values with 0.0
        df['amount'] = df['amount'].fillna(0.0)
    
    # D. Missing Value Architecture
    text_cols = ['description', 'category']
    for col in text_cols:
        if col in df.columns:
            df[col] = df[col].fillna('Unclassified')
    
    numeric_cols = ['amount', 'income', 'expense']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].fillna(0.0)
    
    return df

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    
    if not allowed_file(file.filename):
        return jsonify({"error": "Invalid file type"}), 400
    
    try:
        # Read file with robust line ending handling
        file_stream = io.StringIO(file.stream.read().decode('utf-8'))
        df = pd.read_csv(file_stream, engine='python', sep=None, dtype=str)
        
        # Force clean columns immediately
        df.columns = df.columns.str.strip().str.lower()
        
        # Clean and transform data
        df = clean_and_transform(df)
        
        # Calculate totals based on transaction type
        if 'transaction_type' in df.columns and 'amount' in df.columns:
            total_income = df.loc[
                df['transaction_type'].str.lower().str.contains('income'),
                'amount'
            ].sum()
            
            total_expense = abs(df.loc[
                df['transaction_type'].str.lower().str.contains('expense'),
                'amount'
            ].sum())
        else:
            total_income = 0.0
            total_expense = 0.0
        
        return jsonify({
            "message": "CSV parsed successfully",
            "rows_processed": len(df),
            "total_income": float(total_income),
            "total_expenses": float(total_expense)
        })
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    """File upload endpoint"""
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        # Here we would add actual file processing logic in future sprints
        return jsonify({
            "message": "CSV uploaded and validated successfully",
            "filename": filename
        }), 200
    
    return jsonify({"error": "Invalid file type. Only CSV files are allowed"}), 400

if __name__ == '__main__':
    app.run(port=int(os.getenv('PORT', 5001)))
