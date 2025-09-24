import pandas as pd
import numpy as np
import re
from utils.financial_constants import FINANCIAL_KEYWORDS

class StatementDetector:
    """Automatically detects Income Statement, Balance Sheet, and Cash Flow Statement sections"""
    
    def __init__(self):
        self.income_keywords = FINANCIAL_KEYWORDS['income_statement']
        self.balance_keywords = FINANCIAL_KEYWORDS['balance_sheet']
        self.cashflow_keywords = FINANCIAL_KEYWORDS['cash_flow']
    
    def detect_statements(self, data):
        """Main method to detect all three financial statements"""
        statements = {
            'income_statement': None,
            'balance_sheet': None,
            'cash_flow': None
        }
        
        if isinstance(data, dict):
            # Multiple sheets - analyze each sheet
            for sheet_name, df in data.items():
                statement_type = self._classify_sheet(df, sheet_name)
                if statement_type and statements[statement_type] is None:
                    statements[statement_type] = self._extract_statement_data(df, statement_type)
        else:
            # Single sheet - try to find all statements
            statements = self._detect_statements_in_single_sheet(data)
        
        return statements
    
    def _classify_sheet(self, df, sheet_name):
        """Classify a sheet based on its content and name"""
        sheet_name_lower = sheet_name.lower()
        
        # Check sheet name first
        if any(keyword in sheet_name_lower for keyword in ['income', 'profit', 'p&l', 'pnl']):
            return 'income_statement'
        elif any(keyword in sheet_name_lower for keyword in ['balance', 'bs', 'position']):
            return 'balance_sheet'
        elif any(keyword in sheet_name_lower for keyword in ['cash', 'cf', 'flow']):
            return 'cash_flow'
        
        # Analyze content
        return self._classify_by_content(df)
    
    def _classify_by_content(self, df):
        """Classify sheet based on financial keywords in content"""
        # Convert all data to lowercase strings for analysis
        text_data = []
        for col in df.columns:
            for value in df[col]:
                if pd.notna(value) and str(value).strip():
                    text_data.append(str(value).lower())
        
        content_text = ' '.join(text_data)
        
        # Count keyword matches
        income_score = sum(1 for keyword in self.income_keywords if keyword.lower() in content_text)
        balance_score = sum(1 for keyword in self.balance_keywords if keyword.lower() in content_text)
        cashflow_score = sum(1 for keyword in self.cashflow_keywords if keyword.lower() in content_text)
        
        # Return the statement type with highest score
        scores = {
            'income_statement': income_score,
            'balance_sheet': balance_score,
            'cash_flow': cashflow_score
        }
        
        max_score = max(scores.values())
        if max_score > 0:
            return max(scores.keys(), key=lambda k: scores[k])
        
        return None
    
    def _detect_statements_in_single_sheet(self, df):
        """Detect multiple statements within a single sheet"""
        statements = {
            'income_statement': None,
            'balance_sheet': None,
            'cash_flow': None
        }
        
        # Look for section headers that indicate different statements
        for idx, row in df.iterrows():
            for col in df.columns:
                cell_value = str(row[col]).lower()
                
                # Check for Income Statement section
                if any(keyword in cell_value for keyword in ['income statement', 'profit and loss', 'p&l']):
                    statements['income_statement'] = self._extract_section(df, idx, 'income_statement')
                
                # Check for Balance Sheet section
                elif any(keyword in cell_value for keyword in ['balance sheet', 'statement of financial position']):
                    statements['balance_sheet'] = self._extract_section(df, idx, 'balance_sheet')
                
                # Check for Cash Flow section
                elif any(keyword in cell_value for keyword in ['cash flow', 'statement of cash flows']):
                    statements['cash_flow'] = self._extract_section(df, idx, 'cash_flow')
        
        return statements
    
    def _extract_section(self, df, start_row, statement_type):
        """Extract a specific statement section from a larger sheet"""
        # Find the end of this section (next major header or empty rows)
        end_row = len(df)
        
        for idx in range(start_row + 1, len(df)):
            row_text = ' '.join([str(cell).lower() for cell in df.iloc[idx] if pd.notna(cell)])
            
            # Check if we've hit another statement section
            if any(header in row_text for header in ['income statement', 'balance sheet', 'cash flow']):
                end_row = idx
                break
            
            # Check for significant empty space (likely end of section)
            if idx > start_row + 5:  # Skip first few rows
                if len(row_text.strip()) < 5:  # Mostly empty row
                    # Check next few rows too
                    empty_count = 0
                    for check_idx in range(idx, min(idx + 3, len(df))):
                        check_text = ' '.join([str(cell).lower() for cell in df.iloc[check_idx] if pd.notna(cell)])
                        if len(check_text.strip()) < 5:
                            empty_count += 1
                    
                    if empty_count >= 2:  # Multiple empty rows
                        end_row = idx
                        break
        
        # Extract the section
        section_df = df.iloc[start_row:end_row].copy()
        return self._extract_statement_data(section_df, statement_type)
    
    def _extract_statement_data(self, df, statement_type):
        """Extract and structure financial statement data"""
        # Find the header row (contains period labels like years)
        header_row_idx = self._find_header_row(df)
        
        if header_row_idx is None:
            return df  # Return as-is if no clear header found
        
        # Set the header row as column names
        new_df = df.iloc[header_row_idx + 1:].copy()
        
        # Clean and set column names
        headers = []
        for col_idx, col in enumerate(df.columns):
            header_value = df.iloc[header_row_idx, col_idx]
            if pd.notna(header_value) and str(header_value).strip():
                headers.append(str(header_value).strip())
            else:
                headers.append(f"Col_{col_idx}")
        
        # Handle duplicate column names
        cleaned_headers = []
        seen_headers = {}
        
        for header in headers:
            if header in seen_headers:
                seen_headers[header] += 1
                cleaned_headers.append(f"{header}_{seen_headers[header]}")
            else:
                seen_headers[header] = 0
                cleaned_headers.append(header)
        
        new_df.columns = cleaned_headers
        
        # Reset index
        new_df = new_df.reset_index(drop=True)
        
        # Clean numeric columns
        new_df = self._clean_numeric_data(new_df)
        
        # Filter out empty rows
        new_df = new_df.dropna(how='all')
        
        return new_df
    
    def _find_header_row(self, df):
        """Find the row that likely contains period headers (years)"""
        for idx, row in df.iterrows():
            # Look for year patterns (2019, 2020, etc.) or period indicators
            year_count = 0
            period_indicators = ['actual', 'forecast', 'projection', 'budget', 'fy']
            
            for cell in row:
                if pd.notna(cell):
                    cell_str = str(cell).lower()
                    
                    # Check for year patterns
                    if re.search(r'\b20\d{2}\b', cell_str):
                        year_count += 1
                    
                    # Check for period indicators
                    if any(indicator in cell_str for indicator in period_indicators):
                        year_count += 0.5
            
            # If we found multiple year/period indicators, this is likely the header
            if year_count >= 2:
                return idx
        
        return None
    
    def _clean_numeric_data(self, df):
        """Clean and convert numeric data in financial statements"""
        first_col = str(df.columns[0])  # Ensure it's a string
        for col in df.columns:
            # Skip the first column (usually contains account names)
            if str(col) == first_col:
                continue
            
            # Convert each cell individually to avoid Series issues
            converted_values = []
            for value in df[col]:
                converted_values.append(self._convert_to_numeric(value))
            df[col] = converted_values
        
        return df
    
    def _convert_to_numeric(self, value):
        """Convert financial data to numeric format"""
        # Handle pandas Series case
        if hasattr(value, 'dtype'):  # This is a pandas Series
            return value.apply(self._convert_single_value)
        else:
            return self._convert_single_value(value)
    
    def _convert_single_value(self, value):
        """Convert a single value to numeric format"""
        if pd.isna(value) or str(value).strip() == '':
            return 0
        
        # Convert to string and clean
        str_value = str(value).strip()
        
        # Handle parentheses (negative numbers)
        if str_value.startswith('(') and str_value.endswith(')'):
            str_value = '-' + str_value[1:-1]
        
        # Remove common formatting
        str_value = str_value.replace(',', '').replace('$', '').replace(' ', '')
        
        # Handle percentage
        if str_value.endswith('%'):
            try:
                return float(str_value[:-1]) / 100
            except ValueError:
                return 0
        
        # Try to convert to float
        try:
            return float(str_value)
        except ValueError:
            return str_value  # Return original if not numeric
