import pandas as pd
import numpy as np
import re
from typing import Optional, Dict, Any
from utils.financial_constants import BALANCE_SHEET_CATEGORIES
from modules.excel_model import ExcelModel
from modules.imbalance_analyzer import ImbalanceAnalyzer
from modules.root_cause_analyzer import RootCauseAnalyzer

class BalanceVerifier:
    """Verifies balance sheet equations and identifies imbalances"""
    
    def __init__(self, excel_model: Optional[ExcelModel] = None):
        self.asset_keywords = BALANCE_SHEET_CATEGORIES['assets']
        self.liability_keywords = BALANCE_SHEET_CATEGORIES['liabilities']
        self.equity_keywords = BALANCE_SHEET_CATEGORIES['equity']
        self.tolerance = 1  # Allow $1 tolerance for rounding differences
        self.excel_model = excel_model
        self.imbalance_analyzer = ImbalanceAnalyzer(excel_model) if excel_model else None
        self.root_cause_analyzer = RootCauseAnalyzer()
    
    def verify_balances(self, statements):
        """Main method to verify balance sheet equation: Assets = Liabilities + Equity"""
        if statements.get('balance_sheet') is None:
            return {}
        
        balance_sheet = statements['balance_sheet']
        
        # Create mapping between year names and DataFrame columns
        year_to_column = self._create_year_column_mapping(balance_sheet)
        
# Debug removed for production
        
        results = {}
        for year_name, df_column in year_to_column.items():
            results[year_name] = self._verify_period_balance(balance_sheet, year_name, df_column)
        
        # Add detailed imbalance analysis if Excel model is available
        if self.imbalance_analyzer and any(not result['is_balanced'] for result in results.values()):
            detailed_analysis = self.imbalance_analyzer.analyze_imbalance_sources(results, statements)
            for period in results:
                if period in detailed_analysis:
                    results[period]['detailed_analysis'] = detailed_analysis[period]
                    results[period]['actionable_fixes'] = self.imbalance_analyzer.generate_actionable_fixes({period: detailed_analysis[period]})[period]
        
        # Add root cause analysis for imbalanced periods
        imbalanced_results = {k: v for k, v in results.items() if not v['is_balanced']}
        if imbalanced_results:
            # Note: Root cause analysis requires the Excel file path or bytes
            # This will be provided by the calling code in app.py
            results['_needs_root_cause_analysis'] = True
            results['_imbalanced_periods'] = list(imbalanced_results.keys())
        
        return results
    
    def perform_root_cause_analysis(self, balance_results: Dict, excel_file_path: Optional[str] = None, excel_bytes: Optional[bytes] = None) -> Dict:
        """Perform forensic root cause analysis for imbalanced periods"""
        if not balance_results.get('_needs_root_cause_analysis'):
            return {}
        
        # Filter to imbalanced periods only
        imbalanced_periods = balance_results.get('_imbalanced_periods', [])
        imbalanced_results = {k: v for k, v in balance_results.items() 
                            if k in imbalanced_periods and not k.startswith('_')}
        
        if not imbalanced_results:
            return {}
        
        try:
            root_causes = self.root_cause_analyzer.analyze_root_causes(
                imbalanced_results, excel_file_path, excel_bytes
            )
            return root_causes
        except Exception as e:
            return {'error': f'Root cause analysis failed: {str(e)}'}
    
    def _create_year_column_mapping(self, balance_sheet):
        """Create mapping between year names and DataFrame column names"""
        year_to_column = {}
        
        # Use regex pattern to match year headers with optional letters (P, E, etc.)
        year_pattern = re.compile(r'(20\d{2})[A-Z]*')
        
        # StatementDetector puts year headers as column names, so check column names directly
        first_col = str(balance_sheet.columns[0])  # Ensure it's a string
        for col in balance_sheet.columns:
            if str(col) == first_col:  # Skip account name column
                continue
                
            col_str = str(col).strip()
            
            # Check if column name matches year pattern (search instead of match for more flexibility)
            year_match = year_pattern.search(col_str)
            if year_match:
                # Use the full column name as key, but also map the year-only version
                year_only = year_match.group(1)
                year_to_column[col_str] = col  # Full name like "2023P"
                year_to_column[year_only] = col  # Year only like "2023"
            # The '0.0' columns contain actual zeros, not years
        
        # If still no year columns found, fall back to comprehensive search in data rows
        if not year_to_column:
            for row_idx in range(min(5, len(balance_sheet))):
                for col_idx, col in enumerate(balance_sheet.columns):
                    if col_idx == 0:  # Skip account name column
                        continue
                        
                    value = balance_sheet.iloc[row_idx, col_idx]
                    if pd.notna(value) and value != '':
                        value_str = str(value).strip()
                        
                        year_match = year_pattern.search(value_str)
                        if year_match:
                            # Use both full value and year-only for flexible access
                            year_only = year_match.group(1)
                            year_to_column[value_str] = col  # Full value
                            year_to_column[year_only] = col  # Year only
        
        # Enhanced fallback: use all numeric columns as periods
        if not year_to_column:
            first_col = str(balance_sheet.columns[0])
            period_count = 0
            
            for col in balance_sheet.columns:
                if str(col) == first_col:  # Skip account name column
                    continue
                
                # Check if column contains mostly numeric data
                numeric_count = 0
                total_count = 0
                
                for value in balance_sheet[col]:
                    if pd.notna(value) and value != '':
                        total_count += 1
                        try:
                            float(value)
                            numeric_count += 1
                        except (ValueError, TypeError):
                            pass
                
                if total_count > 0 and numeric_count / total_count > 0.5:
                    # Generate meaningful period names (2020, 2021, 2022, etc.)
                    period_name = f"20{20 + period_count}"  # Start from 2020
                    year_to_column[period_name] = col
                    period_count += 1
        
        return year_to_column
    
    def _verify_period_balance(self, balance_sheet, period, df_column=None):
        """Verify balance for a specific period using explicit total rows"""
        # Use the DataFrame column for lookups
        lookup_column = df_column if df_column is not None else period
        
# Debug removed for production
        
        # First try to find explicit total rows (correct approach)
        totals = self._locate_totals(balance_sheet, lookup_column)
        
        if totals['found_explicit_totals']:
            # Use explicit totals from the model
            total_assets = totals['total_assets']
            total_liabilities_and_equity = totals['total_liabilities_and_equity']
            
            # Calculate imbalance using explicit totals
            imbalance = total_assets - total_liabilities_and_equity
            
            # Extract individual components for reporting
            total_liabilities = totals.get('total_liabilities', 0)
            total_equity = totals.get('total_equity', 0)
            
            # Only run detailed analysis if there's an actual imbalance
            potential_causes = []
            if abs(imbalance) > self.tolerance:
                # Fallback to categorization for cause identification only - use correct column name
                categorized_items = self._categorize_balance_sheet_items(balance_sheet, lookup_column)
                potential_causes = self._identify_imbalance_causes(
                    balance_sheet, lookup_column, categorized_items, imbalance
                )
            else:
                categorized_items = {}
            
            return {
                'total_assets': total_assets,
                'total_liabilities': total_liabilities,
                'total_equity': total_equity,
                'imbalance': imbalance,
                'is_balanced': abs(imbalance) <= self.tolerance,
                'potential_causes': potential_causes,
                'categorized_items': categorized_items,
                'used_explicit_totals': True
            }
        else:
            # Fallback to categorization method (legacy behavior) - use correct column name
            categorized_items = self._categorize_balance_sheet_items(balance_sheet, lookup_column)
            
            # Calculate totals excluding any row starting with 'total' to avoid double counting
            filtered_categorized = self._filter_totals_from_categorization(categorized_items)
            
            total_assets = sum(filtered_categorized['assets'].values())
            total_liabilities = sum(filtered_categorized['liabilities'].values())
            total_equity = sum(filtered_categorized['equity'].values())
            
            # Calculate imbalance
            imbalance = total_assets - (total_liabilities + total_equity)
            
            # Identify potential causes if imbalanced
            potential_causes = []
            if abs(imbalance) > self.tolerance:
                potential_causes = self._identify_imbalance_causes(
                    balance_sheet, period, categorized_items, imbalance
                )
                potential_causes.append("Note: Could not locate explicit total rows - using keyword-based categorization")
            
            return {
                'total_assets': total_assets,
                'total_liabilities': total_liabilities,
                'total_equity': total_equity,
                'imbalance': imbalance,
                'is_balanced': abs(imbalance) <= self.tolerance,
                'potential_causes': potential_causes,
                'categorized_items': categorized_items,
                'used_explicit_totals': False
            }
    
    def _locate_totals(self, balance_sheet, period) -> Dict[str, Any]:
        """Locate explicit total rows in the balance sheet using pattern matching"""
        account_col = balance_sheet.columns[0]
        result = {
            'found_explicit_totals': False,
            'total_assets': 0,
            'total_liabilities_and_equity': 0,
            'total_liabilities': 0,
            'total_equity': 0
        }
        
        # Patterns for total rows (case insensitive, ordered by specificity)
        total_assets_patterns = [
            r'^total\s+assets?$',  # Most specific first
            r'^assets?$'  # Less specific, only if no "total assets" found
        ]
        
        total_liab_equity_patterns = [
            r'^total\s+liabilities?\s+and\s+(stockholders?|shareholders?|owners?)\s*\'?\s*equity$',
            r'^total\s+liabilities?\s+and\s+equity$',
            r'^liabilities?\s+and\s+(stockholders?|shareholders?|owners?)\s*\'?\s*equity$'
        ]
        
        total_liabilities_patterns = [
            r'^total\s+liabilities?$',
            r'^liabilities?$'
        ]
        
        total_equity_patterns = [
            r'^total\s+(stockholders?|shareholders?|owners?)\s*\'?\s*equity$',
            r'^total\s+equity$',
            r'^(stockholders?|shareholders?|owners?)\s*\'?\s*equity$'
        ]
        
        found_assets = False
        found_liab_equity = False
        found_liabilities = False
        found_equity = False
        
        for idx, row in balance_sheet.iterrows():
            account_name = str(row[account_col]).lower().strip()
            value = row[period]
            
            # Skip empty accounts or non-numeric values
            if not account_name or pd.isna(value) or account_name in ['', 'nan']:
                continue
            
            try:
                numeric_value = float(value)
            except (ValueError, TypeError):
                continue
            
            # Normalize account name
            normalized_name = re.sub(r'\s+', ' ', account_name.strip())
            
            # Check for total assets (prefer most specific matches)
            if not found_assets:
                for pattern in total_assets_patterns:
                    if re.match(pattern, normalized_name, re.IGNORECASE):
                        # Exclude subtotals like "total current assets"
                        if not any(qualifier in normalized_name for qualifier in ['current', 'noncurrent', 'non-current', 'long-term', 'short-term']):
                            # Only accept if we find a non-zero value or it's the most specific pattern
                            if numeric_value != 0 or pattern == total_assets_patterns[0]:
                                result['total_assets'] = numeric_value
                                found_assets = True
                                break
            
            # Check for total liabilities and equity combined (prefer non-zero values)
            for pattern in total_liab_equity_patterns:
                if re.match(pattern, normalized_name, re.IGNORECASE):
                    # Always prefer non-zero values; update even if already found if this value is non-zero
                    if numeric_value != 0 or result['total_liabilities_and_equity'] == 0:
                        result['total_liabilities_and_equity'] = numeric_value
                        found_liab_equity = True
                        # Don't break - continue looking for non-zero values
            
            # Check for separate total liabilities
            if not found_liabilities:
                for pattern in total_liabilities_patterns:
                    if re.match(pattern, normalized_name, re.IGNORECASE):
                        # Exclude subtotals
                        if not any(qualifier in normalized_name for qualifier in ['current', 'noncurrent', 'non-current', 'long-term', 'short-term']):
                            result['total_liabilities'] = numeric_value
                            found_liabilities = True
                            break
            
            # Check for total equity
            if not found_equity:
                for pattern in total_equity_patterns:
                    if re.match(pattern, normalized_name, re.IGNORECASE):
                        result['total_equity'] = numeric_value
                        found_equity = True
                        break
        
        # If we found assets and either combined total or separate liabilities + equity
        if found_assets and (found_liab_equity or (found_liabilities and found_equity)):
            result['found_explicit_totals'] = True
            
            # If we found separate liabilities and equity but not combined, calculate combined
            if not found_liab_equity and found_liabilities and found_equity:
                result['total_liabilities_and_equity'] = result['total_liabilities'] + result['total_equity']
        
        return result
    
    def _filter_totals_from_categorization(self, categorized_items):
        """Filter out total rows from categorized items to avoid double counting"""
        filtered = {
            'assets': {},
            'liabilities': {},
            'equity': {},
            'unclassified': {}
        }
        
        for category, items in categorized_items.items():
            for account_name, value in items.items():
                # Skip accounts that start with 'total' to avoid double counting
                if not account_name.lower().startswith('total'):
                    # Also skip accounts that contain qualifying words that suggest they're subtotals
                    if not any(word in account_name.lower() for word in ['total', 'subtotal', 'sum of']):
                        filtered[category][account_name] = value
        
        return filtered
    
    def _categorize_balance_sheet_items(self, balance_sheet, period):
        """Categorize balance sheet items into assets, liabilities, and equity"""
        categorized = {
            'assets': {},
            'liabilities': {},
            'equity': {},
            'unclassified': {}
        }
        
        account_col = balance_sheet.columns[0]
        
        for idx, row in balance_sheet.iterrows():
            account_name = str(row[account_col]).lower().strip()
            value = row[period]
            
            # Skip empty accounts or non-numeric values
            if not account_name or pd.isna(value) or account_name in ['', 'nan']:
                continue
            
            try:
                numeric_value = float(value)
            except (ValueError, TypeError):
                continue
            
            # Skip zero values
            if numeric_value == 0:
                continue
            
            # Categorize based on keywords
            category = self._classify_account(account_name)
            categorized[category][account_name] = numeric_value
        
        return categorized
    
    def _classify_account(self, account_name):
        """Classify an account as asset, liability, equity, or unclassified"""
        account_lower = account_name.lower()
        
        # Check assets
        for keyword in self.asset_keywords:
            if keyword.lower() in account_lower:
                return 'assets'
        
        # Check liabilities
        for keyword in self.liability_keywords:
            if keyword.lower() in account_lower:
                return 'liabilities'
        
        # Check equity
        for keyword in self.equity_keywords:
            if keyword.lower() in account_lower:
                return 'equity'
        
        return 'unclassified'
    
    def _identify_imbalance_causes(self, balance_sheet, period, categorized_items, imbalance):
        """Identify potential causes of balance sheet imbalance"""
        causes = []
        
        # Check for unclassified items
        unclassified = categorized_items['unclassified']
        if unclassified:
            causes.append(f"Unclassified items worth ${sum(unclassified.values()):,.0f}: {', '.join(unclassified.keys())}")
        
        # Check for missing major categories
        if not categorized_items['assets']:
            causes.append("No assets detected - check account naming conventions")
        
        if not categorized_items['liabilities'] and not categorized_items['equity']:
            causes.append("No liabilities or equity detected - check account naming conventions")
        
        # Check for unusual relationships
        total_assets = sum(categorized_items['assets'].values())
        total_liabilities = sum(categorized_items['liabilities'].values())
        total_equity = sum(categorized_items['equity'].values())
        
        if total_equity < 0 and abs(total_equity) > total_assets * 0.1:
            causes.append("Negative equity detected - possible retained earnings or accumulated losses issue")
        
        if total_liabilities > total_assets * 2:
            causes.append("Liabilities significantly exceed assets - possible classification error")
        
        # Suggest specific imbalance resolution
        if imbalance > 0:
            causes.append(f"Assets exceed Liabilities + Equity by ${imbalance:,.0f} - missing liabilities or overstated assets")
        else:
            causes.append(f"Liabilities + Equity exceed Assets by ${abs(imbalance):,.0f} - missing assets or overstated liabilities/equity")
        
        # Check for plug figures or balancing items
        for category_name, items in categorized_items.items():
            for account, value in items.items():
                if any(keyword in account.lower() for keyword in ['plug', 'balance', 'balancing', 'adjustment']):
                    causes.append(f"Potential plug figure detected: {account} (${value:,.0f})")
        
        return causes
    
    def get_balance_trends(self, statements):
        """Analyze balance sheet trends over time"""
        if statements.get('balance_sheet') is None:
            return {}
        
        balance_results = self.verify_balances(statements)
        
        trends = {
            'periods': list(balance_results.keys()),
            'total_assets': [result['total_assets'] for result in balance_results.values()],
            'total_liabilities': [result['total_liabilities'] for result in balance_results.values()],
            'total_equity': [result['total_equity'] for result in balance_results.values()],
            'imbalances': [result['imbalance'] for result in balance_results.values()]
        }
        
        return trends
    
    def calculate_leverage_ratios(self, statements):
        """Calculate key leverage and liquidity ratios"""
        if statements.get('balance_sheet') is None:
            return {}
        
        balance_results = self.verify_balances(statements)
        ratios = {}
        
        for period, result in balance_results.items():
            total_assets = result['total_assets']
            total_liabilities = result['total_liabilities']
            total_equity = result['total_equity']
            
            period_ratios = {}
            
            if total_assets > 0:
                period_ratios['debt_to_assets'] = total_liabilities / total_assets
                
            if total_equity > 0:
                period_ratios['debt_to_equity'] = total_liabilities / total_equity
                
            if total_assets > 0:
                period_ratios['equity_ratio'] = total_equity / total_assets
            
            ratios[period] = period_ratios
        
        return ratios
