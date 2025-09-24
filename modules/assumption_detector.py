import pandas as pd
import numpy as np
import re
from utils.financial_constants import ASSUMPTION_PATTERNS

class AssumptionDetector:
    """Detects projection assumptions and key drivers in financial models"""
    
    def __init__(self):
        self.growth_patterns = ASSUMPTION_PATTERNS['growth_rates']
        self.margin_patterns = ASSUMPTION_PATTERNS['margins']
        self.ratio_patterns = ASSUMPTION_PATTERNS['ratios']
    
    def detect_assumptions(self, statements):
        """Main method to detect all types of assumptions"""
        assumptions = {
            'growth_rates': [],
            'margins': [],
            'ratios': [],
            'key_drivers': [],
            'assumptions_summary': {}
        }
        
        # Detect growth rates
        assumptions['growth_rates'] = self._detect_growth_rates(statements)
        
        # Detect margins
        assumptions['margins'] = self._detect_margins(statements)
        
        # Detect financial ratios
        assumptions['ratios'] = self._detect_ratios(statements)
        
        # Identify key drivers
        assumptions['key_drivers'] = self._identify_key_drivers(statements)
        
        # Create summary
        assumptions['assumptions_summary'] = self._create_summary(assumptions)
        
        return assumptions
    
    def _detect_growth_rates(self, statements):
        """Detect growth rate assumptions from income statement"""
        growth_rates = []
        
        if statements.get('income_statement') is None:
            return growth_rates
        
        income_statement = statements['income_statement']
        periods = self._get_numeric_periods(income_statement)
        
        if len(periods) < 2:
            return growth_rates
        
        account_col = income_statement.columns[0]
        
        # Analyze key income statement items
        key_items = ['revenue', 'sales', 'income', 'ebitda', 'operating income']
        
        for idx, row in income_statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            # Check if this row contains a key item
            if any(item in account_name for item in key_items):
                values = []
                for period in periods:
                    try:
                        value = float(row[period])
                        values.append(value)
                    except (ValueError, TypeError):
                        values.append(None)
                
                # Calculate growth rates
                growth_data = self._calculate_growth_rates(account_name, periods, values)
                if growth_data:
                    growth_rates.extend(growth_data)
        
        return growth_rates
    
    def _calculate_growth_rates(self, item_name, periods, values):
        """Calculate year-over-year growth rates"""
        growth_data = []
        
        for i in range(1, len(values)):
            if values[i-1] is not None and values[i] is not None and values[i-1] != 0:
                growth_rate = (values[i] - values[i-1]) / abs(values[i-1])
                
                growth_data.append({
                    'Item': item_name.title(),
                    'Period': f"{periods[i-1]} to {periods[i]}",
                    'Rate': f"{growth_rate:.1%}",
                    'Rate_Decimal': growth_rate,
                    'Previous_Value': values[i-1],
                    'Current_Value': values[i]
                })
        
        return growth_data
    
    def _detect_margins(self, statements):
        """Detect margin assumptions from income statement"""
        margins = []
        
        if statements.get('income_statement') is None:
            return margins
        
        income_statement = statements['income_statement']
        periods = self._get_numeric_periods(income_statement)
        
        # Find revenue line
        revenue_values = self._find_revenue_line(income_statement, periods)
        if not revenue_values:
            return margins
        
        account_col = income_statement.columns[0]
        
        # Calculate margins for key items
        margin_items = ['gross profit', 'operating income', 'ebitda', 'net income']
        
        for idx, row in income_statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(item in account_name for item in margin_items):
                for i, period in enumerate(periods):
                    try:
                        item_value = float(row[period])
                        revenue_value = revenue_values[i]
                        
                        if revenue_value != 0:
                            margin = item_value / revenue_value
                            
                            margins.append({
                                'Item': account_name.title(),
                                'Period': period,
                                'Margin': f"{margin:.1%}",
                                'Margin_Decimal': margin,
                                'Item_Value': item_value,
                                'Revenue_Value': revenue_value
                            })
                    except (ValueError, TypeError):
                        continue
        
        return margins
    
    def _find_revenue_line(self, income_statement, periods):
        """Find the revenue/sales line in income statement"""
        account_col = income_statement.columns[0]
        revenue_keywords = ['revenue', 'sales', 'net sales', 'total revenue']
        
        for idx, row in income_statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword in account_name for keyword in revenue_keywords):
                values = []
                for period in periods:
                    try:
                        # Handle both string and numeric column names
                        if period in income_statement.columns:
                            value = float(row[period])
                        elif str(period) in income_statement.columns:
                            value = float(row[str(period)])
                        else:
                            # Try to find matching column with similar name
                            matching_cols = [col for col in income_statement.columns if str(period).replace('.0', '') in str(col)]
                            if matching_cols:
                                value = float(row[matching_cols[0]])
                            else:
                                value = 0
                        values.append(value)
                    except (ValueError, TypeError, KeyError):
                        values.append(0)
                return values
        
        return []
    
    def _detect_ratios(self, statements):
        """Detect financial ratios and assumptions"""
        ratios = []
        
        # Working capital ratios
        if statements.get('balance_sheet') is not None:
            ratios.extend(self._calculate_working_capital_ratios(statements))
        
        # Debt ratios
        if statements.get('balance_sheet') is not None:
            ratios.extend(self._calculate_debt_ratios(statements))
        
        # Activity ratios
        if statements.get('income_statement') is not None and statements.get('balance_sheet') is not None:
            ratios.extend(self._calculate_activity_ratios(statements))
        
        return ratios
    
    def _calculate_working_capital_ratios(self, statements):
        """Calculate working capital related ratios"""
        ratios = []
        balance_sheet = statements['balance_sheet']
        periods = self._get_numeric_periods(balance_sheet)
        
        # Find current assets and current liabilities
        current_assets = self._find_balance_sheet_item(balance_sheet, ['current assets'], periods)
        current_liabilities = self._find_balance_sheet_item(balance_sheet, ['current liabilities'], periods)
        
        for i, period in enumerate(periods):
            if current_assets and current_liabilities and len(current_assets) > i and len(current_liabilities) > i:
                if current_liabilities[i] != 0:
                    current_ratio = current_assets[i] / current_liabilities[i]
                    
                    ratios.append({
                        'Ratio': 'Current Ratio',
                        'Period': period,
                        'Value': f"{current_ratio:.2f}",
                        'Value_Decimal': current_ratio,
                        'Formula': 'Current Assets / Current Liabilities'
                    })
        
        return ratios
    
    def _calculate_debt_ratios(self, statements):
        """Calculate debt-related ratios"""
        ratios = []
        balance_sheet = statements['balance_sheet']
        periods = self._get_numeric_periods(balance_sheet)
        
        # Find total debt and total equity
        total_debt = self._find_balance_sheet_item(balance_sheet, ['total debt', 'total liabilities'], periods)
        total_equity = self._find_balance_sheet_item(balance_sheet, ['total equity', 'shareholders equity'], periods)
        
        for i, period in enumerate(periods):
            if total_debt and total_equity and len(total_debt) > i and len(total_equity) > i:
                if total_equity[i] != 0:
                    debt_to_equity = total_debt[i] / total_equity[i]
                    
                    ratios.append({
                        'Ratio': 'Debt-to-Equity',
                        'Period': period,
                        'Value': f"{debt_to_equity:.2f}",
                        'Value_Decimal': debt_to_equity,
                        'Formula': 'Total Debt / Total Equity'
                    })
        
        return ratios
    
    def _calculate_activity_ratios(self, statements):
        """Calculate activity/efficiency ratios"""
        ratios = []
        
        # Asset turnover, inventory turnover, etc.
        income_statement = statements['income_statement']
        balance_sheet = statements['balance_sheet']
        
        periods = self._get_numeric_periods(income_statement)
        
        # Revenue from income statement
        revenue = self._find_revenue_line(income_statement, periods)
        
        # Total assets from balance sheet
        total_assets = self._find_balance_sheet_item(balance_sheet, ['total assets'], periods)
        
        for i, period in enumerate(periods):
            if revenue and total_assets and len(revenue) > i and len(total_assets) > i:
                if total_assets[i] != 0:
                    asset_turnover = revenue[i] / total_assets[i]
                    
                    ratios.append({
                        'Ratio': 'Asset Turnover',
                        'Period': period,
                        'Value': f"{asset_turnover:.2f}",
                        'Value_Decimal': asset_turnover,
                        'Formula': 'Revenue / Total Assets'
                    })
        
        return ratios
    
    def _find_balance_sheet_item(self, balance_sheet, keywords, periods):
        """Find a specific item in balance sheet"""
        account_col = balance_sheet.columns[0]
        
        for idx, row in balance_sheet.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword.lower() in account_name for keyword in keywords):
                values = []
                for period in periods:
                    try:
                        # Handle both string and numeric column names
                        if period in balance_sheet.columns:
                            value = float(row[period])
                        elif str(period) in balance_sheet.columns:
                            value = float(row[str(period)])
                        else:
                            # Try to find matching column with similar name
                            matching_cols = [col for col in balance_sheet.columns if str(period).replace('.0', '') in str(col)]
                            if matching_cols:
                                value = float(row[matching_cols[0]])
                            else:
                                value = 0
                        values.append(value)
                    except (ValueError, TypeError, KeyError):
                        values.append(0)
                return values
        
        return []
    
    def _identify_key_drivers(self, statements):
        """Identify key drivers that impact multiple statements"""
        key_drivers = []
        
        # Revenue growth as a key driver
        if statements.get('income_statement') is not None:
            revenue_growth = self._analyze_revenue_growth_impact(statements)
            if revenue_growth:
                key_drivers.append(revenue_growth)
        
        # Working capital assumptions
        if statements.get('balance_sheet') is not None:
            working_capital_driver = self._analyze_working_capital_assumptions(statements)
            if working_capital_driver:
                key_drivers.append(working_capital_driver)
        
        # Capital expenditure assumptions
        if statements.get('cash_flow') is not None:
            capex_driver = self._analyze_capex_assumptions(statements)
            if capex_driver:
                key_drivers.append(capex_driver)
        
        return key_drivers
    
    def _analyze_revenue_growth_impact(self, statements):
        """Analyze revenue growth as a key driver"""
        income_statement = statements['income_statement']
        periods = self._get_numeric_periods(income_statement)
        
        revenue_values = self._find_revenue_line(income_statement, periods)
        
        if len(revenue_values) >= 2:
            # Calculate average growth rate
            growth_rates = []
            for i in range(1, len(revenue_values)):
                if revenue_values[i-1] != 0:
                    growth_rate = (revenue_values[i] - revenue_values[i-1]) / abs(revenue_values[i-1])
                    growth_rates.append(growth_rate)
            
            if growth_rates:
                avg_growth = sum(growth_rates) / len(growth_rates)
                
                return {
                    'name': 'Revenue Growth Rate',
                    'current_value': f"{avg_growth:.1%}",
                    'impact_description': 'Drives operating income, working capital requirements, and cash flow',
                    'formula': '(Current Period Revenue - Prior Period Revenue) / Prior Period Revenue',
                    'dependencies': ['Market conditions', 'Pricing strategy', 'Volume assumptions'],
                    'affects_statements': ['Income Statement', 'Balance Sheet', 'Cash Flow']
                }
        
        return None
    
    def _analyze_working_capital_assumptions(self, statements):
        """Analyze working capital as a key driver"""
        return {
            'name': 'Working Capital Management',
            'current_value': 'Based on historical ratios',
            'impact_description': 'Affects cash flow timing and financing requirements',
            'formula': 'Current Assets - Current Liabilities',
            'dependencies': ['Collection periods', 'Payment terms', 'Inventory turnover'],
            'affects_statements': ['Balance Sheet', 'Cash Flow']
        }
    
    def _analyze_capex_assumptions(self, statements):
        """Analyze capital expenditure assumptions"""
        return {
            'name': 'Capital Expenditure',
            'current_value': 'Based on growth and maintenance needs',
            'impact_description': 'Drives asset base growth and depreciation',
            'formula': 'Growth CapEx + Maintenance CapEx',
            'dependencies': ['Revenue growth', 'Asset utilization', 'Technology needs'],
            'affects_statements': ['Balance Sheet', 'Cash Flow', 'Income Statement (via depreciation)']
        }
    
    def _get_numeric_periods(self, df):
        """Get columns that contain numeric period data"""
        periods = []
        
        first_col = str(df.columns[0])  # Ensure it's a string
        for col in df.columns:
            if str(col) == first_col:  # Skip first column (account names)
                continue
            
            # Check if column contains mostly numeric data
            numeric_count = 0
            total_count = 0
            
            for value in df[col]:
                if pd.notna(value) and value != '':
                    total_count += 1
                    try:
                        float(value)
                        numeric_count += 1
                    except (ValueError, TypeError):
                        pass
            
            if total_count > 0 and numeric_count / total_count > 0.5:
                periods.append(col)
        
        return periods
    
    def _create_summary(self, assumptions):
        """Create a summary of detected assumptions"""
        summary: dict = {
            'total_growth_rates': len(assumptions['growth_rates']),
            'total_margins': len(assumptions['margins']),
            'total_ratios': len(assumptions['ratios']),
            'total_key_drivers': len(assumptions['key_drivers'])
        }
        
        # Add key insights
        if assumptions['growth_rates']:
            avg_growth = np.mean([item['Rate_Decimal'] for item in assumptions['growth_rates'] if 'Rate_Decimal' in item])
            summary['average_growth_rate'] = f"{avg_growth:.1%}"
        
        return summary
