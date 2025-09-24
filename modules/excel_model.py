"""
Excel Model Analyzer - Maps DataFrame data to Excel cell references and analyzes formulas
"""

import pandas as pd
import numpy as np
import openpyxl
from openpyxl.utils import get_column_letter, column_index_from_string
import re
from typing import Dict, List, Tuple, Optional, Any
from io import BytesIO

class ExcelModel:
    """Maps financial statement data to Excel cell references and analyzes formulas"""
    
    def __init__(self, excel_file_path: Optional[str] = None, excel_bytes: Optional[bytes] = None):
        self.workbook: Optional[openpyxl.Workbook] = None
        self.cell_index: Dict[str, Dict[str, Dict[str, Any]]] = {}  # {sheet: {cell_ref: {value, formula, row, col}}}
        self.dataframe_mapping: Dict[str, Dict] = {}  # Maps (sheet, account_name, period) -> cell_ref
        self.formula_dependencies: Dict[str, List[str]] = {}  # {cell_ref: [referenced_cells]}
        
        if excel_file_path:
            self._load_workbook_from_path(excel_file_path)
        elif excel_bytes:
            self._load_workbook_from_bytes(excel_bytes)
    
    def _load_workbook_from_path(self, file_path: str):
        """Load workbook from file path"""
        try:
            self.workbook = openpyxl.load_workbook(file_path, data_only=False)
            self._build_cell_index()
        except Exception as e:
            raise ValueError(f"Error loading workbook: {str(e)}")
    
    def _load_workbook_from_bytes(self, excel_bytes: bytes):
        """Load workbook from bytes"""
        try:
            self.workbook = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=False)
            self._build_cell_index()
        except Exception as e:
            raise ValueError(f"Error loading workbook from bytes: {str(e)}")
    
    def _build_cell_index(self):
        """Build comprehensive index of all cells with values and formulas"""
        if not self.workbook:
            return
            
        for sheet_name in self.workbook.sheetnames:
            sheet = self.workbook[sheet_name]
            self.cell_index[sheet_name] = {}
            
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.value is not None:
                        cell_ref = f"{get_column_letter(cell.column)}{cell.row}"
                        self.cell_index[sheet_name][cell_ref] = {
                            'value': cell.value,
                            'formula': cell.value if isinstance(cell.value, str) and cell.value.startswith('=') else None,
                            'row': cell.row,
                            'col': cell.column,
                            'displayed_value': getattr(cell, 'displayed_value', cell.value)
                        }
    
    def map_dataframe_to_excel(self, statements: Dict[str, pd.DataFrame]) -> Dict[str, Dict]:
        """Map DataFrame data to Excel cell references"""
        mappings = {}
        
        for statement_name, df in statements.items():
            if df is None:
                continue
                
            # Find the most likely sheet for this statement
            sheet_name = self._find_matching_sheet(statement_name)
            if not sheet_name:
                continue
            
            # Map accounts and periods to cell references
            sheet_mapping = self._map_statement_to_sheet(df, sheet_name)
            mappings[statement_name] = {
                'sheet_name': sheet_name,
                'mapping': sheet_mapping,
                'periods': self._extract_periods(df),
                'accounts': self._extract_accounts(df)
            }
        
        self.dataframe_mapping = mappings
        return mappings
    
    def _find_matching_sheet(self, statement_name: str) -> Optional[str]:
        """Find Excel sheet that matches the financial statement"""
        statement_keywords = {
            'income_statement': ['p&l', 'profit', 'loss', 'income'],
            'balance_sheet': ['balance', 'sheet', 'position'],
            'cash_flow': ['cash', 'flow']
        }
        
        keywords = statement_keywords.get(statement_name, [])
        
        if not self.workbook:
            return None
            
        for sheet_name in self.workbook.sheetnames:
            sheet_lower = sheet_name.lower()
            if any(keyword in sheet_lower for keyword in keywords):
                return sheet_name
        
        return None
    
    def _map_statement_to_sheet(self, df: pd.DataFrame, sheet_name: str) -> Dict[Tuple[str, str], str]:
        """Map (account_name, period) combinations to Excel cell references"""
        mapping = {}
        
        if sheet_name not in self.cell_index:
            return mapping
        
        # Get account column (first column)
        account_col = df.columns[0]
        
        # Find period headers in Excel sheet
        period_columns = [str(col) for col in df.columns[1:]]
        period_mapping = self._find_period_headers(sheet_name, period_columns)
        
        # Find account rows in Excel sheet
        account_mapping = self._find_account_rows(sheet_name, df[account_col].tolist())
        
        # Create mappings for each (account, period) combination
        for account_name in df[account_col]:
            account_name_clean = str(account_name).strip().lower()
            if account_name_clean in account_mapping:
                excel_row = account_mapping[account_name_clean]
                
                for period in df.columns[1:]:
                    period_clean = str(period).strip()
                    if period_clean in period_mapping:
                        excel_col = period_mapping[period_clean]
                        cell_ref = f"{get_column_letter(excel_col)}{excel_row}"
                        mapping[(account_name, period)] = cell_ref
        
        return mapping
    
    def _find_period_headers(self, sheet_name: str, periods: List[str]) -> Dict[str, int]:
        """Find Excel columns that correspond to DataFrame periods"""
        period_mapping = {}
        sheet_cells = self.cell_index[sheet_name]
        
        for period in periods:
            period_variations = [
                str(period),
                str(period).replace('.0', ''),
                str(period).replace('E', ''),
                str(period).replace('P', ''),
                str(period).strip()
            ]
            
            for cell_ref, cell_data in sheet_cells.items():
                cell_value_str = str(cell_data['value']).strip()
                
                if any(var in cell_value_str for var in period_variations):
                    period_mapping[str(period)] = cell_data['col']
                    break
        
        return period_mapping
    
    def _find_account_rows(self, sheet_name: str, accounts: List[str]) -> Dict[str, int]:
        """Find Excel rows that correspond to DataFrame accounts"""
        account_mapping = {}
        sheet_cells = self.cell_index[sheet_name]
        
        for account in accounts:
            if pd.isna(account) or str(account).strip() == '':
                continue
            
            account_clean = str(account).strip().lower()
            
            for cell_ref, cell_data in sheet_cells.items():
                cell_value_str = str(cell_data['value']).strip().lower()
                
                # Look for exact matches or close matches
                if (account_clean in cell_value_str or 
                    cell_value_str in account_clean or
                    self._fuzzy_match(account_clean, cell_value_str)):
                    account_mapping[account_clean] = cell_data['row']
                    break
        
        return account_mapping
    
    def _fuzzy_match(self, text1: str, text2: str, threshold: float = 0.7) -> bool:
        """Simple fuzzy matching for account names"""
        if len(text1) < 3 or len(text2) < 3:
            return False
        
        # Check if key words match
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        if words1 and words2:
            common_words = words1.intersection(words2)
            similarity = len(common_words) / max(len(words1), len(words2))
            return similarity >= threshold
        
        return False
    
    def _extract_periods(self, df: pd.DataFrame) -> List[str]:
        """Extract period columns from DataFrame"""
        return [col for col in df.columns if col != df.columns[0]]
    
    def _extract_accounts(self, df: pd.DataFrame) -> List[str]:
        """Extract account names from DataFrame"""
        return df[df.columns[0]].tolist()
    
    def parse_formulas(self) -> Dict[str, List[str]]:
        """Parse formulas and extract cell dependencies"""
        dependencies = {}
        
        for sheet_name, sheet_cells in self.cell_index.items():
            for cell_ref, cell_data in sheet_cells.items():
                formula = cell_data['formula']
                if formula:
                    references = self._extract_cell_references(formula, sheet_name)
                    if references:
                        full_cell_ref = f"{sheet_name}!{cell_ref}"
                        dependencies[full_cell_ref] = references
        
        self.formula_dependencies = dependencies
        return dependencies
    
    def _extract_cell_references(self, formula: str, current_sheet: str) -> List[str]:
        """Extract all cell references from a formula"""
        references = []
        
        # Remove the = sign
        formula = formula[1:] if formula.startswith('=') else formula
        
        # Pattern for cell references (A1, $A$1, Sheet1!A1, etc.)
        cell_pattern = r'(?:([A-Za-z_][A-Za-z0-9_]*)\!)?(\$?[A-Z]+\$?\d+(?:\:\$?[A-Z]+\$?\d+)?)'
        
        matches = re.findall(cell_pattern, formula)
        
        for sheet_ref, cell_ref in matches:
            # Use current sheet if no sheet specified
            sheet = sheet_ref if sheet_ref else current_sheet
            
            # Handle ranges (A1:B10)
            if ':' in cell_ref:
                start_cell, end_cell = cell_ref.split(':')
                expanded_refs = self._expand_range(start_cell, end_cell)
                for ref in expanded_refs:
                    references.append(f"{sheet}!{ref}")
            else:
                references.append(f"{sheet}!{cell_ref}")
        
        return references
    
    def _expand_range(self, start_cell: str, end_cell: str) -> List[str]:
        """Expand a cell range (A1:B3) into individual cell references"""
        try:
            # Remove $ signs for processing
            start_clean = start_cell.replace('$', '')
            end_clean = end_cell.replace('$', '')
            
            # Parse start and end coordinates
            start_col_match = re.match(r'([A-Z]+)', start_clean)
            start_row_match = re.search(r'(\d+)', start_clean)
            end_col_match = re.match(r'([A-Z]+)', end_clean)
            end_row_match = re.search(r'(\d+)', end_clean)
            
            if not all([start_col_match, start_row_match, end_col_match, end_row_match]):
                return []
            
            start_col = column_index_from_string(start_col_match.group(1)) if start_col_match else 1
            start_row = int(start_row_match.group(1)) if start_row_match else 1
            end_col = column_index_from_string(end_col_match.group(1)) if end_col_match else 1
            end_row = int(end_row_match.group(1)) if end_row_match else 1
            
            references = []
            for row in range(start_row, end_row + 1):
                for col in range(start_col, end_col + 1):
                    cell_ref = f"{get_column_letter(col)}{row}"
                    references.append(cell_ref)
            
            return references
        except Exception:
            return []
    
    def get_cell_info(self, sheet_name: str, cell_ref: str) -> Optional[Dict]:
        """Get detailed information about a specific cell"""
        if sheet_name in self.cell_index and cell_ref in self.cell_index[sheet_name]:
            return self.cell_index[sheet_name][cell_ref]
        return None
    
    def find_total_cells(self, statement_type: str) -> Dict[str, Dict[str, str]]:
        """Find total cells for Assets, Liabilities, and Equity in balance sheet"""
        if statement_type != 'balance_sheet':
            return {}
        
        mapping = self.dataframe_mapping.get('balance_sheet', {})
        if not mapping:
            return {}
        
        sheet_name = mapping['sheet_name']
        periods = mapping['periods']
        
        total_cells = {}
        
        # Keywords for total lines
        total_keywords = {
            'total_assets': ['total assets', 'total asset'],
            'total_liabilities': ['total liabilities', 'total liability'],
            'total_equity': ['total equity', 'total stockholders equity', 'total shareholders equity']
        }
        
        for total_type, keywords in total_keywords.items():
            period_cells = {}
            
            for period in periods:
                for account_keyword in keywords:
                    for (account, per), cell_ref in mapping['mapping'].items():
                        if (str(per) == str(period) and 
                            any(keyword in str(account).lower() for keyword in keywords)):
                            period_cells[period] = cell_ref
                            break
                    if period in period_cells:
                        break
            
            if period_cells:
                total_cells[total_type] = period_cells
        
        return total_cells