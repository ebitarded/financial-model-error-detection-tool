import pandas as pd
import numpy as np
import streamlit as st
from io import BytesIO
import openpyxl
from openpyxl.utils import get_column_letter

class FileProcessor:
    """Handles file upload and initial processing of Excel/CSV files"""
    
    def __init__(self):
        self.supported_formats = ['xlsx', 'xls', 'csv']
        self.excel_model = None  # Store Excel model for detailed analysis
    
    def load_file(self, uploaded_file):
        """Load and process uploaded file"""
        file_extension = uploaded_file.name.split('.')[-1].lower()
        
        if file_extension not in self.supported_formats:
            raise ValueError(f"Unsupported file format: {file_extension}")
        
        if file_extension == 'csv':
            return self._load_csv(uploaded_file)
        else:
            return self._load_excel(uploaded_file)
    
    def _load_csv(self, uploaded_file):
        """Load CSV file"""
        try:
            # Try different encodings
            encodings = ['utf-8', 'latin-1', 'cp1252']
            
            for encoding in encodings:
                try:
                    uploaded_file.seek(0)
                    df = pd.read_csv(uploaded_file, encoding=encoding)
                    return self._clean_dataframe(df)
                except UnicodeDecodeError:
                    continue
            
            raise ValueError("Could not decode the CSV file with any supported encoding")
            
        except Exception as e:
            raise ValueError(f"Error reading CSV file: {str(e)}")
    
    def _load_excel(self, uploaded_file):
        """Load Excel file using openpyxl for better structure preservation"""
        try:
            return self._load_excel_openpyxl(uploaded_file)
        except Exception as e:
            # Fallback to pandas method
            print(f"openpyxl loading failed: {e}, falling back to pandas")
            return self._load_excel_pandas(uploaded_file)
    
    def _load_excel_openpyxl(self, uploaded_file):
        """Load Excel file with openpyxl for better year detection"""
        import openpyxl
        from io import BytesIO
        
        # Load workbook with both value and formula access
        file_bytes = uploaded_file.getvalue()
        wb_vals = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True, read_only=True)
        wb_form = openpyxl.load_workbook(BytesIO(file_bytes), data_only=False, read_only=True)
        
        sheets_data = {}
        self.excel_model = {}  # Store for later use
        
        for sheet_name in wb_vals.sheetnames:
            ws_vals = wb_vals[sheet_name]
            ws_form = wb_form[sheet_name]
            
            # Convert to DataFrame with proper year detection
            df = self._openpyxl_to_dataframe(ws_vals, ws_form, sheet_name)
            sheets_data[sheet_name] = df
        
        # If only one sheet, return the dataframe directly
        if len(sheets_data) == 1:
            return list(sheets_data.values())[0]
        
        return sheets_data
    
    def _openpyxl_to_dataframe(self, ws_vals, ws_form, sheet_name):
        """Convert openpyxl worksheet to DataFrame with proper year headers"""
        # Read all data from worksheet
        data = []
        max_row = min(ws_vals.max_row or 100, 100)  # Limit to first 100 rows
        max_col = min(ws_vals.max_column or 50, 50)  # Limit to first 50 columns
        
        for row in range(1, max_row + 1):
            row_data = []
            for col in range(1, max_col + 1):
                cell = ws_vals.cell(row=row, column=col)
                value = cell.value
                if value is None:
                    row_data.append('')
                else:
                    row_data.append(value)
            data.append(row_data)
        
        # Create DataFrame
        df = pd.DataFrame(data)
        
        # Find header row with years
        header_row_idx = self._find_year_header_row(df)
        
# Debug removed for production
        
        if header_row_idx is not None:
            # Extract headers and data
            headers = []
            for col_idx in range(len(df.columns)):
                header_val = df.iloc[header_row_idx, col_idx]
                if pd.notna(header_val) and str(header_val).strip():
                    # Try to extract year from various formats
                    year_str = self._extract_year_from_cell(header_val)
                    if year_str:
                        headers.append(year_str)
                    else:
                        headers.append(str(header_val).strip())
                else:
                    headers.append(f"Col_{col_idx}")
            
            # Handle duplicates
            final_headers = self._resolve_duplicate_headers(headers)
            
# Debug removed for production
            
            # Create new DataFrame with proper headers
            data_df = df.iloc[header_row_idx + 1:].copy()
            data_df.columns = final_headers
            data_df = data_df.reset_index(drop=True)
            
            # Clean the data
            return self._clean_dataframe(data_df)
        else:
            # No clear header found, use original approach
            return self._clean_dataframe(df)
    
    def _find_year_header_row(self, df):
        """Find row containing year headers"""
        import re
        import streamlit as st
        # Updated pattern to include letters after years (like 2023P, 2024E)
        year_pattern = re.compile(r'\b(19|20)\d{2}[A-Z]*\b')
        
        for row_idx in range(min(15, len(df))):
            year_count = 0
            for col_idx in range(len(df.columns)):
                cell_val = df.iloc[row_idx, col_idx]
                if pd.notna(cell_val):
                    cell_str = str(cell_val)
                    # Check for year patterns or date objects
                    if year_pattern.search(cell_str):
                        year_count += 1
                    elif hasattr(cell_val, 'year'):  # datetime object
                        year_count += 1
            
            if year_count >= 2:  # Found at least 2 years
                return row_idx
        return None
    
    def _extract_year_from_cell(self, cell_value):
        """Extract year string from cell value, ignoring letters like P/E after years"""
        import re
        
        if pd.isna(cell_value):
            return None
        
        # Handle datetime objects
        if hasattr(cell_value, 'year'):
            return str(cell_value.year)
        
        # Handle strings and numbers
        cell_str = str(cell_value).strip()
        # Look for 4-digit year (19xx or 20xx) followed by optional letters (P, E, etc.)
        year_pattern = re.compile(r'\b(19|20)(\d{2})[A-Z]*\b')
        match = year_pattern.search(cell_str)
        if match:
            # Return just the 4-digit year part, ignoring letters
            return match.group(1) + match.group(2)
        
        return None
    
    def _resolve_duplicate_headers(self, headers):
        """Resolve duplicate header names"""
        seen = {}
        result = []
        
        for header in headers:
            if header in seen:
                seen[header] += 1
                result.append(f"{header}_{seen[header]}")
            else:
                seen[header] = 0
                result.append(header)
        
        return result
    
    def _load_excel_pandas(self, uploaded_file):
        """Fallback pandas-based Excel loading"""
        try:
            # Read all sheets
            excel_file = pd.ExcelFile(uploaded_file)
            sheets_data = {}
            
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(uploaded_file, sheet_name=sheet_name, header=None, usecols=None)
                sheets_data[sheet_name] = self._clean_dataframe(df)
            
            # If only one sheet, return the dataframe directly
            if len(sheets_data) == 1:
                return list(sheets_data.values())[0]
            return sheets_data
            
        except Exception as e:
            raise ValueError(f"Error reading Excel file: {str(e)}")
    
    def _clean_dataframe(self, df):
        """Clean and standardize dataframe"""
        # Remove completely empty rows and columns
        df = df.dropna(how='all').dropna(axis=1, how='all')
        
        # Reset index
        df = df.reset_index(drop=True)
        
        # Convert column names to strings
        df.columns = [str(col) for col in df.columns]
        
        # Clean and standardize data types to avoid PyArrow serialization errors
        first_col = str(df.columns[0])  # Ensure it's a string
        for col in df.columns:
            col_name = str(col)  # Ensure column name is a string
            if col_name == first_col:  # First column is usually account names (text)
                df[col] = df[col].fillna('').astype(str)
            else:  # Other columns are usually numeric data
                # Try to convert to numeric, keeping original values for non-numeric
                numeric_series = pd.to_numeric(df[col], errors='coerce')
                
                # Count non-null values in original and numeric series
                original_count = len(df[col].dropna())
                numeric_count = len(numeric_series.dropna())
                
                if original_count > 0 and (numeric_count / original_count) > 0.5:
                    # Numeric column - fill NaN with 0 and ensure float type
                    df[col] = numeric_series.fillna(0.0).astype(float)
                else:
                    # Text column - fill NaN with empty string and ensure string type
                    df[col] = df[col].fillna('').astype(str)
        
        return df
    
    def extract_formulas(self, uploaded_file):
        """Extract formulas from Excel file for assumption detection"""
        if not uploaded_file.name.endswith(('.xlsx', '.xls')):
            return {}
        
        try:
            # Load workbook with openpyxl to access formulas
            workbook = openpyxl.load_workbook(BytesIO(uploaded_file.getvalue()), data_only=False)
            formulas = {}
            
            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                sheet_formulas = {}
                
                for row in sheet.iter_rows():
                    for cell in row:
                        if cell.value and isinstance(cell.value, str) and cell.value.startswith('='):
                            cell_ref = f"{get_column_letter(cell.column)}{cell.row}"
                            sheet_formulas[cell_ref] = cell.value
                
                if sheet_formulas:
                    formulas[sheet_name] = sheet_formulas
            
            return formulas
            
        except Exception as e:
            st.warning(f"Could not extract formulas: {str(e)}")
            return {}
    
    def detect_data_types(self, df):
        """Detect and classify data types in the dataframe"""
        data_types = {}
        
        for col in df.columns:
            # Check if column contains mostly numbers
            numeric_count = 0
            text_count = 0
            date_count = 0
            
            for value in df[col]:
                if pd.isna(value) or str(value).strip() == '':
                    continue
                
                # Try to convert to number
                try:
                    float(str(value).replace(',', '').replace('$', '').replace('(', '-').replace(')', ''))
                    numeric_count += 1
                except ValueError:
                    # Check if it's a date
                    try:
                        pd.to_datetime(str(value))
                        date_count += 1
                    except:
                        text_count += 1
            
            total = numeric_count + text_count + date_count
            if total == 0:
                data_types[col] = 'empty'
            elif numeric_count / total > 0.7:
                data_types[col] = 'numeric'
            elif date_count / total > 0.7:
                data_types[col] = 'date'
            else:
                data_types[col] = 'text'
        
        return data_types
