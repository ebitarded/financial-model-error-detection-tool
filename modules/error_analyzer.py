import pandas as pd
import numpy as np
from utils.financial_constants import COMMON_ERRORS

class ErrorAnalyzer:
    """Analyzes financial models to identify errors and inconsistencies"""
    
    def __init__(self):
        self.tolerance = 1  # $1 tolerance for rounding differences
        self.error_patterns = COMMON_ERRORS
    
    def analyze_errors(self, statements, balance_results, assumptions):
        """Main method to analyze all types of errors"""
        errors = []
        
        # Balance sheet errors
        errors.extend(self._analyze_balance_errors(balance_results))
        
        # Formula and calculation errors
        errors.extend(self._analyze_formula_errors(statements))
        
        # Consistency errors between statements
        errors.extend(self._analyze_consistency_errors(statements))
        
        # Assumption-related errors
        errors.extend(self._analyze_assumption_errors(assumptions, statements))
        
        # Data validation errors
        errors.extend(self._analyze_data_validation_errors(statements))
        
        # Prioritize errors by severity
        errors = self._prioritize_errors(errors)
        
        return errors
    
    def _analyze_balance_errors(self, balance_results):
        """Analyze balance sheet equation errors"""
        errors = []
        
        for period, result in balance_results.items():
            if not result['is_balanced']:
                imbalance = result['imbalance']
                
                error = {
                    'title': f'Balance Sheet Imbalance - {period}',
                    'severity': 'Critical',
                    'location': f'Balance Sheet, {period}',
                    'description': f'Assets do not equal Liabilities + Equity. Imbalance: ${imbalance:,.0f}',
                    'imbalance_amount': imbalance,
                    'potential_causes': result['potential_causes'],
                    'suggested_fix': self._suggest_balance_fix(result),
                    'affected_cells': [f'Balance Sheet totals for {period}'],
                    'error_type': 'Balance'
                }
                
                errors.append(error)
        
        return errors
    
    def _suggest_balance_fix(self, balance_result):
        """Suggest fixes for balance sheet imbalances"""
        imbalance = balance_result['imbalance']
        suggestions = []
        
        # Use detailed analysis if available
        if 'detailed_analysis' in balance_result:
            detailed = balance_result['detailed_analysis']
            
            if detailed['missing_components']:
                missing_count = len(detailed['missing_components'])
                missing_amount = sum(item['value'] for item in detailed['missing_components'])
                suggestions.append(f"Add {missing_count} missing components totaling ${missing_amount:,.0f}")
            
            if detailed['extra_components']:
                extra_count = len(detailed['extra_components'])
                extra_amount = sum(item['value'] for item in detailed['extra_components'])
                suggestions.append(f"Remove {extra_count} incorrect components totaling ${extra_amount:,.0f}")
            
            if detailed['broken_links']:
                suggestions.append(f"Fix {len(detailed['broken_links'])} broken cell references")
            
            if 'actionable_fixes' in balance_result:
                high_priority_fixes = [fix for fix in balance_result['actionable_fixes'] if fix['priority'] == 'High']
                if high_priority_fixes:
                    suggestions.append(f"See {len(high_priority_fixes)} specific actionable fixes below")
        
        # Fallback to generic suggestions
        if not suggestions:
            if abs(imbalance) < 100:
                suggestions.append("Check for rounding differences in calculations")
            
            if balance_result['categorized_items']['unclassified']:
                suggestions.append("Review and properly classify unclassified items")
            
            if imbalance > 0:
                suggestions.append("Assets exceed Liabilities + Equity - check for missing liabilities or overstated assets")
            else:
                suggestions.append("Liabilities + Equity exceed Assets - check for missing assets or overstated liabilities")
        
        return '; '.join(suggestions)
    
    def _analyze_formula_errors(self, statements):
        """Analyze potential formula and calculation errors"""
        errors = []
        
        # Check for circular references (simplified detection)
        errors.extend(self._detect_circular_references(statements))
        
        # Check for broken formulas or hard-coded values
        errors.extend(self._detect_hardcoded_values(statements))
        
        # Check for inconsistent calculation methods
        errors.extend(self._detect_calculation_inconsistencies(statements))
        
        return errors
    
    def _detect_circular_references(self, statements):
        """Detect potential circular references"""
        errors = []
        
        # This is a simplified check - in practice, would need access to actual formulas
        # For now, we'll check for unusual patterns that might indicate circular references
        
        for statement_name, statement in statements.items():
            if statement is None:
                continue
            
            # Look for identical values across multiple periods (possible circular reference indicator)
            numeric_cols = self._get_numeric_columns(statement)
            
            if len(numeric_cols) >= 2:
                for idx, row in statement.iterrows():
                    values = []
                    for col in numeric_cols:
                        try:
                            value = float(row[col])
                            values.append(value)
                        except (ValueError, TypeError):
                            continue
                    
                    # Check if all values are identical (and non-zero)
                    if len(set(values)) == 1 and values[0] != 0 and len(values) >= 3:
                        account_name = str(row[statement.columns[0]])
                        
                        errors.append({
                            'title': f'Potential Circular Reference - {account_name}',
                            'severity': 'Warning',
                            'location': f'{statement_name}, {account_name}',
                            'description': f'Account "{account_name}" has identical values across all periods, which may indicate a circular reference',
                            'suggested_fix': 'Review formulas for this account to ensure they reference appropriate input cells',
                            'affected_cells': [f'{statement_name}: {account_name}'],
                            'error_type': 'Formula'
                        })
        
        return errors
    
    def _detect_hardcoded_values(self, statements):
        """Detect potential hard-coded values that should be formula-driven"""
        errors = []
        
        # Look for unusual patterns that might indicate hard-coding
        for statement_name, statement in statements.items():
            if statement is None:
                continue
            
            numeric_cols = self._get_numeric_columns(statement)
            
            for idx, row in statement.iterrows():
                account_name = str(row[statement.columns[0]])
                
                # Skip if account name suggests it should be hard-coded
                if any(keyword in account_name.lower() for keyword in ['assumption', 'input', 'rate', 'percentage']):
                    continue
                
                # Check for round numbers in projection periods
                for col in numeric_cols:
                    try:
                        value = float(row[col])
                        
                        # Check if it's a suspiciously round number
                        if value != 0 and value % 1000 == 0 and value >= 10000:
                            errors.append({
                                'title': f'Potential Hard-Coded Value - {account_name}',
                                'severity': 'Warning',
                                'location': f'{statement_name}, {account_name}, {col}',
                                'description': f'Value ${value:,.0f} appears to be hard-coded (round number)',
                                'suggested_fix': 'Consider using formula-driven calculations instead of hard-coded values',
                                'affected_cells': [f'{statement_name}: {account_name}, {col}'],
                                'error_type': 'Formula'
                            })
                    except (ValueError, TypeError):
                        continue
        
        return errors
    
    def _detect_calculation_inconsistencies(self, statements):
        """Detect inconsistent calculation methods"""
        errors = []
        
        # Check for inconsistent growth rate applications
        if statements.get('income_statement') is not None:
            errors.extend(self._check_growth_consistency(statements['income_statement']))
        
        return errors
    
    def _check_growth_consistency(self, income_statement):
        """Check for inconsistent growth rate applications"""
        errors = []
        numeric_cols = self._get_numeric_columns(income_statement)
        
        if len(numeric_cols) < 3:  # Need at least 3 periods
            return errors
        
        # Check revenue growth consistency
        revenue_row = self._find_revenue_row(income_statement)
        if revenue_row is not None:
            revenue_values = []
            for col in numeric_cols:
                try:
                    value = float(revenue_row[col])
                    revenue_values.append(value)
                except (ValueError, TypeError):
                    revenue_values.append(None)
            
            # Calculate growth rates
            growth_rates = []
            for i in range(1, len(revenue_values)):
                if revenue_values[i-1] and revenue_values[i] and revenue_values[i-1] != 0:
                    growth_rate = (revenue_values[i] - revenue_values[i-1]) / abs(revenue_values[i-1])
                    growth_rates.append(growth_rate)
            
            # Check for unusual variations in growth rates
            if len(growth_rates) >= 2:
                growth_std = np.std(growth_rates)
                if growth_std > 0.5:  # Very high variation
                    errors.append({
                        'title': 'Inconsistent Revenue Growth Rates',
                        'severity': 'Warning',
                        'location': 'Income Statement, Revenue',
                        'description': f'Revenue growth rates vary significantly (std dev: {growth_std:.1%})',
                        'suggested_fix': 'Review revenue growth assumptions for consistency',
                        'affected_cells': ['Revenue line items'],
                        'error_type': 'Calculation'
                    })
        
        return errors
    
    def _analyze_consistency_errors(self, statements):
        """Analyze consistency between financial statements"""
        errors = []
        
        # Check net income consistency between Income Statement and Cash Flow
        errors.extend(self._check_net_income_consistency(statements))
        
        # Check depreciation consistency
        errors.extend(self._check_depreciation_consistency(statements))
        
        # Check working capital consistency
        errors.extend(self._check_working_capital_consistency(statements))
        
        return errors
    
    def _check_net_income_consistency(self, statements):
        """Check net income consistency between statements"""
        errors = []
        
        if statements.get('income_statement') is None or statements.get('cash_flow') is None:
            return errors
        
        # Find net income in both statements
        income_net_income = self._find_account_values(statements['income_statement'], ['net income', 'net profit'])
        cf_net_income = self._find_account_values(statements['cash_flow'], ['net income', 'net profit'])
        
        if income_net_income and cf_net_income:
            for period in income_net_income.keys():
                if period in cf_net_income:
                    income_value = income_net_income[period]
                    cf_value = cf_net_income[period]
                    
                    if abs(income_value - cf_value) > self.tolerance:
                        errors.append({
                            'title': f'Net Income Inconsistency - {period}',
                            'severity': 'Critical',
                            'location': f'Income Statement vs Cash Flow, {period}',
                            'description': f'Net income differs between statements: IS: ${income_value:,.0f}, CF: ${cf_value:,.0f}',
                            'suggested_fix': 'Ensure net income figures are linked between statements',
                            'affected_cells': [f'Net Income in both statements for {period}'],
                            'error_type': 'Consistency'
                        })
        
        return errors
    
    def _check_depreciation_consistency(self, statements):
        """Check depreciation consistency between statements"""
        errors = []
        
        # This would check depreciation in Income Statement vs Cash Flow vs Balance Sheet changes
        # Simplified implementation for demonstration
        
        return errors
    
    def _check_working_capital_consistency(self, statements):
        """Check working capital changes consistency"""
        errors = []
        
        # This would verify working capital changes between Balance Sheet and Cash Flow
        # Simplified implementation for demonstration
        
        return errors
    
    def _analyze_assumption_errors(self, assumptions, statements):
        """Analyze assumption-related errors"""
        errors = []
        
        # Check for unrealistic growth rates
        if assumptions.get('growth_rates'):
            for growth_item in assumptions['growth_rates']:
                if 'Rate_Decimal' in growth_item:
                    rate = growth_item['Rate_Decimal']
                    
                    if abs(rate) > 1.0:  # Greater than 100% growth
                        errors.append({
                            'title': f'Unrealistic Growth Rate - {growth_item["Item"]}',
                            'severity': 'Warning',
                            'location': f'Income Statement, {growth_item["Item"]}',
                            'description': f'Growth rate of {growth_item["Rate"]} may be unrealistic',
                            'suggested_fix': 'Review growth assumptions for reasonableness',
                            'affected_cells': [f'{growth_item["Item"]} projections'],
                            'error_type': 'Assumption'
                        })
        
        # Check for unrealistic margins
        if assumptions.get('margins'):
            for margin_item in assumptions['margins']:
                if 'Margin_Decimal' in margin_item:
                    margin = margin_item['Margin_Decimal']
                    
                    if margin > 1.0 or margin < -1.0:  # Greater than 100% margin
                        errors.append({
                            'title': f'Unrealistic Margin - {margin_item["Item"]}',
                            'severity': 'Warning',
                            'location': f'Income Statement, {margin_item["Item"]}',
                            'description': f'Margin of {margin_item["Margin"]} may be unrealistic',
                            'suggested_fix': 'Review margin calculations and assumptions',
                            'affected_cells': [f'{margin_item["Item"]} calculations'],
                            'error_type': 'Assumption'
                        })
        
        return errors
    
    def _analyze_data_validation_errors(self, statements):
        """Analyze data validation errors"""
        errors = []
        
        # Check for missing data
        errors.extend(self._check_missing_data(statements))
        
        # Check for data type errors
        errors.extend(self._check_data_types(statements))
        
        return errors
    
    def _check_missing_data(self, statements):
        """Check for missing critical data"""
        errors = []
        
        for statement_name, statement in statements.items():
            if statement is None:
                errors.append({
                    'title': f'Missing {statement_name.replace("_", " ").title()}',
                    'severity': 'Critical',
                    'location': f'{statement_name}',
                    'description': f'The {statement_name.replace("_", " ")} could not be detected or is missing',
                    'suggested_fix': 'Ensure the statement is properly formatted and contains recognizable account names',
                    'affected_cells': ['Entire statement'],
                    'error_type': 'Data'
                })
        
        return errors
    
    def _check_data_types(self, statements):
        """Check for data type errors"""
        errors = []
        
        for statement_name, statement in statements.items():
            if statement is None:
                continue
            
            numeric_cols = self._get_numeric_columns(statement)
            
            for col in numeric_cols:
                for idx, value in enumerate(statement[col]):
                    if pd.notna(value) and value != '':
                        try:
                            float(value)
                        except (ValueError, TypeError):
                            account_name = str(statement.iloc[idx, 0])
                            
                            errors.append({
                                'title': f'Invalid Data Type - {account_name}',
                                'severity': 'Warning',
                                'location': f'{statement_name}, {account_name}, {col}',
                                'description': f'Non-numeric value "{value}" found in numeric column',
                                'suggested_fix': 'Replace with numeric value or formula',
                                'affected_cells': [f'{statement_name}: {account_name}, {col}'],
                                'error_type': 'Data'
                            })
        
        return errors
    
    def _prioritize_errors(self, errors):
        """Prioritize errors by severity and impact"""
        priority_order = {'Critical': 1, 'Warning': 2, 'Info': 3}
        
        return sorted(errors, key=lambda x: (
            priority_order.get(x.get('severity', 'Info'), 3),
            x.get('title', '')
        ))
    
    def _get_numeric_columns(self, df):
        """Get columns that should contain numeric data"""
        numeric_cols = []
        
        first_col = str(df.columns[0])  # Ensure it's a string
        for col in df.columns:
            if str(col) == first_col:  # Skip first column (account names)
                continue
            numeric_cols.append(col)
        
        return numeric_cols
    
    def _find_revenue_row(self, income_statement):
        """Find the revenue row in income statement"""
        account_col = income_statement.columns[0]
        revenue_keywords = ['revenue', 'sales', 'net sales', 'total revenue']
        
        for idx, row in income_statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword in account_name for keyword in revenue_keywords):
                return row
        
        return None
    
    def _find_account_values(self, statement, keywords):
        """Find values for accounts matching keywords"""
        account_col = statement.columns[0]
        values = {}
        
        for idx, row in statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword.lower() in account_name for keyword in keywords):
                for col in statement.columns[1:]:
                    try:
                        value = float(row[col])
                        values[col] = value
                    except (ValueError, TypeError):
                        continue
                break
        
        return values
