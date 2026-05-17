import io
import os
import pandas as pd
from flask import Flask, jsonify, request
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Security Configuration
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024  # 2MB size limit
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
        # Remove currency symbols and whitespace but preserve numbers
        amt_str = amt_str.str.replace(r'[\$,]', '', regex=True).str.strip()
        
        # Handle accounting notation: convert (200.75) to -200.75
        amt_str = amt_str.str.replace(r'\(([\d.]+)\)', r'-\1', regex=True)
        
        # Handle double negatives: convert --400.25 to -400.25
        amt_str = amt_str.str.replace(r'--', '-')
        
        # Convert to numeric - be more permissive with number formats
        df['amount'] = pd.to_numeric(amt_str, errors='coerce')
        
        # Only fill NA for truly invalid strings
        df['amount'] = df['amount'].fillna(0.0)
    
    # 4. Handle Missing Values in Descriptive Columns
    for col in ['property_address', 'transaction_type', 'notes']:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().fillna('Unclassified')
            
    return df

@app.route('/upload', methods=['POST'])
def secure_upload():
    """Secure file upload endpoint"""
    # 1. Catch completely empty requests with zero payload properties
    if not request.data and not request.files and not request.form:
        return jsonify({"error": "No file provided"}), 400

    # 2. If a payload exists, strictly validate the protocol content-type header first
    if request.content_type and not request.content_type.startswith('multipart/form-data'):
        return jsonify({"error": "Invalid request content type. Expected multipart/form-data"}), 400

    # 3. Now that the protocol is verified, extract the file key safely
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400
    
    file = request.files['file']
    
    # Validate file selection
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
    
    # Sanitize filename
    filename = secure_filename(file.filename)
    
    # Validate file extension and type
    if not filename.lower().endswith('.csv'):
        return jsonify({"error": "Invalid file extension. Only .csv files are allowed"}), 400
    
    if file.content_type != 'text/csv':
        return jsonify({"error": "Invalid content type. Only text/csv is allowed"}), 400
    
    try:
        # Read CSV directly into memory
        df = pd.read_csv(file)
        
        # Run data cleaning pipeline
        cleaned_df = clean_and_transform(df)
        
        # Convert to list of dictionaries
        records = cleaned_df.to_dict(orient='records')
        
        return jsonify({
            "message": "File processed successfully",
            "data": records
        }), 200
    
    except Exception as e:
        return jsonify({"error": f"File processing error: {str(e)}"}), 500

if __name__ == '__main__':
    app.run(port=int(os.getenv('PORT', 5001)))
