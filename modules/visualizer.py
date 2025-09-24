import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
import networkx as nx

class Visualizer:
    """Creates interactive visualizations for financial model analysis"""
    
    def __init__(self):
        self.color_palette = {
            'assets': '#1f77b4',
            'liabilities': '#ff7f0e', 
            'equity': '#2ca02c',
            'revenue': '#d62728',
            'expenses': '#9467bd',
            'cash_inflow': '#17becf',
            'cash_outflow': '#e377c2'
        }
    
    def create_data_flow_diagram(self, statements):
        """Create a network diagram showing data flow between statements"""
        try:
            # Create a simplified network representation
            fig = go.Figure()
            
            # Define nodes (statements and key line items)
            nodes = {
                'Income Statement': {'x': 0, 'y': 1, 'color': '#1f77b4'},
                'Balance Sheet': {'x': 1, 'y': 0.5, 'color': '#ff7f0e'},
                'Cash Flow': {'x': 0.5, 'y': 0, 'color': '#2ca02c'},
                'Net Income': {'x': 0.25, 'y': 0.75, 'color': '#d62728'},
                'Working Capital': {'x': 0.75, 'y': 0.75, 'color': '#9467bd'},
                'Cash Balance': {'x': 0.5, 'y': 0.25, 'color': '#17becf'}
            }
            
            # Add nodes
            for node, attrs in nodes.items():
                fig.add_trace(go.Scatter(
                    x=[attrs['x']], 
                    y=[attrs['y']],
                    mode='markers+text',
                    marker=dict(size=50, color=attrs['color']),
                    text=[node],
                    textposition="middle center",
                    textfont=dict(size=10, color='white'),
                    name=node,
                    showlegend=False
                ))
            
            # Add connections
            connections = [
                ('Income Statement', 'Net Income'),
                ('Net Income', 'Cash Flow'),
                ('Balance Sheet', 'Working Capital'),
                ('Working Capital', 'Cash Flow'),
                ('Cash Flow', 'Cash Balance'),
                ('Cash Balance', 'Balance Sheet')
            ]
            
            for start, end in connections:
                start_pos = nodes[start]
                end_pos = nodes[end]
                
                fig.add_trace(go.Scatter(
                    x=[start_pos['x'], end_pos['x']],
                    y=[start_pos['y'], end_pos['y']],
                    mode='lines',
                    line=dict(color='gray', width=2),
                    showlegend=False,
                    hoverinfo='skip'
                ))
            
            fig.update_layout(
                title="Financial Model Data Flow",
                xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                plot_bgcolor='white',
                height=400
            )
            
            return fig
            
        except Exception as e:
            return None
    
    def create_income_trends(self, income_statement):
        """Create income statement trend visualization"""
        try:
            # Get numeric periods
            periods = self._get_numeric_periods(income_statement)
            
            if len(periods) < 2:
                return None
            
            # Find key items to plot
            key_items = ['revenue', 'gross profit', 'operating income', 'net income']
            
            fig = go.Figure()
            
            for item_keyword in key_items:
                values = self._find_account_trend(income_statement, [item_keyword], periods)
                
                if values:
                    fig.add_trace(go.Scatter(
                        x=periods,
                        y=list(values.values()),
                        mode='lines+markers',
                        name=item_keyword.title(),
                        line=dict(width=3)
                    ))
            
            fig.update_layout(
                title="Income Statement Trends",
                xaxis_title="Period",
                yaxis_title="Amount ($)",
                hovermode='x unified',
                height=400
            )
            
            return fig
            
        except Exception as e:
            return None
    
    def create_balance_composition(self, balance_sheet):
        """Create balance sheet composition visualization"""
        try:
            periods = self._get_numeric_periods(balance_sheet)
            
            if not periods:
                return None
            
            # Use the most recent period
            latest_period = periods[-1]
            
            # Get major categories
            assets = self._get_category_total(balance_sheet, ['assets'], latest_period)
            liabilities = self._get_category_total(balance_sheet, ['liabilities'], latest_period)
            equity = self._get_category_total(balance_sheet, ['equity'], latest_period)
            
            # Create side-by-side pie charts
            fig = make_subplots(
                rows=1, cols=2,
                subplot_titles=('Sources of Capital', 'Use of Capital'),
                specs=[[{"type": "pie"}, {"type": "pie"}]]
            )
            
            # Sources (Liabilities + Equity)
            if liabilities > 0 or equity > 0:
                fig.add_trace(go.Pie(
                    labels=['Liabilities', 'Equity'],
                    values=[liabilities, equity],
                    hole=0.3,
                    marker_colors=['#ff7f0e', '#2ca02c']
                ), row=1, col=1)
            
            # Uses (Assets)
            if assets > 0:
                # Try to break down assets
                current_assets = self._get_category_total(balance_sheet, ['current assets'], latest_period)
                fixed_assets = assets - current_assets if current_assets > 0 else assets
                
                if current_assets > 0:
                    fig.add_trace(go.Pie(
                        labels=['Current Assets', 'Fixed Assets'],
                        values=[current_assets, fixed_assets],
                        hole=0.3,
                        marker_colors=['#1f77b4', '#d62728']
                    ), row=1, col=2)
                else:
                    fig.add_trace(go.Pie(
                        labels=['Total Assets'],
                        values=[assets],
                        hole=0.3,
                        marker_colors=['#1f77b4']
                    ), row=1, col=2)
            
            fig.update_layout(
                title=f"Balance Sheet Composition - {latest_period}",
                height=400
            )
            
            return fig
            
        except Exception as e:
            return None
    
    def create_cashflow_waterfall(self, cash_flow):
        """Create cash flow waterfall chart"""
        try:
            periods = self._get_numeric_periods(cash_flow)
            
            if not periods:
                return None
            
            # Use the most recent period
            latest_period = periods[-1]
            
            # Find key cash flow components
            operating_cf = self._find_account_value(cash_flow, ['operating cash flow', 'cash from operations'], latest_period)
            investing_cf = self._find_account_value(cash_flow, ['investing cash flow', 'cash from investing'], latest_period)
            financing_cf = self._find_account_value(cash_flow, ['financing cash flow', 'cash from financing'], latest_period)
            
            # Create waterfall chart
            categories = ['Operating CF', 'Investing CF', 'Financing CF', 'Net Cash Flow']
            values = [operating_cf, investing_cf, financing_cf, operating_cf + investing_cf + financing_cf]
            
            colors = ['green' if v >= 0 else 'red' for v in values[:-1]] + ['blue']
            
            fig = go.Figure(go.Waterfall(
                name="Cash Flow",
                orientation="v",
                measure=["relative", "relative", "relative", "total"],
                x=categories,
                text=[f"${v:,.0f}" for v in values],
                y=values,
                connector={"line": {"color": "rgb(63, 63, 63)"}},
                increasing={"marker": {"color": "green"}},
                decreasing={"marker": {"color": "red"}},
                totals={"marker": {"color": "blue"}}
            ))
            
            fig.update_layout(
                title=f"Cash Flow Waterfall - {latest_period}",
                yaxis_title="Cash Flow ($)",
                height=400
            )
            
            return fig
            
        except Exception as e:
            return None
    
    def analyze_model_structure(self, statements):
        """Analyze and return model structure information"""
        try:
            structure = {
                'statements_detected': {},
                'data_quality': {},
                'period_coverage': {},
                'key_metrics': {}
            }
            
            # Analyze each statement
            for statement_name, statement in statements.items():
                if statement is not None:
                    structure['statements_detected'][statement_name] = {
                        'status': 'Detected',
                        'rows': len(statement),
                        'columns': len(statement.columns),
                        'periods': len(self._get_numeric_periods(statement))
                    }
                    
                    # Data quality metrics
                    structure['data_quality'][statement_name] = self._analyze_data_quality(statement)
                else:
                    structure['statements_detected'][statement_name] = {
                        'status': 'Not Found',
                        'rows': 0,
                        'columns': 0,
                        'periods': 0
                    }
            
            # Period coverage analysis
            all_periods = set()
            for statement_name, statement in statements.items():
                if statement is not None:
                    periods = self._get_numeric_periods(statement)
                    all_periods.update(periods)
            
            structure['period_coverage'] = {
                'total_periods': len(all_periods),
                'periods': sorted(list(all_periods)),
                'historical_vs_forecast': self._classify_periods(sorted(list(all_periods)))
            }
            
            return structure
            
        except Exception as e:
            return {'error': str(e)}
    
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
                if pd.notna(value) and str(value).strip() != '':
                    total_count += 1
                    try:
                        float(value)
                        numeric_count += 1
                    except (ValueError, TypeError):
                        pass
            
            if total_count > 0 and numeric_count / total_count > 0.5:
                periods.append(col)
        
        return periods
    
    def _find_account_trend(self, statement, keywords, periods):
        """Find trend data for specific account"""
        account_col = statement.columns[0]
        
        for idx, row in statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword.lower() in account_name for keyword in keywords):
                values = {}
                for period in periods:
                    try:
                        value = float(row[period])
                        values[period] = value
                    except (ValueError, TypeError):
                        values[period] = 0
                return values
        
        return {}
    
    def _get_category_total(self, balance_sheet, keywords, period):
        """Get total for a category of accounts"""
        total = 0
        account_col = balance_sheet.columns[0]
        
        for idx, row in balance_sheet.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword.lower() in account_name for keyword in keywords):
                try:
                    value = float(row[period])
                    total += value
                except (ValueError, TypeError):
                    continue
        
        return total
    
    def _find_account_value(self, statement, keywords, period):
        """Find value for a specific account"""
        account_col = statement.columns[0]
        
        for idx, row in statement.iterrows():
            account_name = str(row[account_col]).lower().strip()
            
            if any(keyword.lower() in account_name for keyword in keywords):
                try:
                    return float(row[period])
                except (ValueError, TypeError):
                    continue
        
        return 0
    
    def _analyze_data_quality(self, statement):
        """Analyze data quality metrics for a statement"""
        total_cells = len(statement) * len(statement.columns)
        empty_cells = statement.isnull().sum().sum() + (statement == '').sum().sum()
        
        numeric_periods = self._get_numeric_periods(statement)
        numeric_cells = 0
        valid_numeric = 0
        
        for period in numeric_periods:
            for value in statement[period]:
                if pd.notna(value) and str(value).strip() != '':
                    numeric_cells += 1
                    try:
                        float(value)
                        valid_numeric += 1
                    except (ValueError, TypeError):
                        pass
        
        return {
            'completeness': f"{((total_cells - empty_cells) / total_cells * 100):.1f}%",
            'numeric_validity': f"{(valid_numeric / numeric_cells * 100):.1f}%" if numeric_cells > 0 else "N/A",
            'total_cells': total_cells,
            'empty_cells': empty_cells
        }
    
    def _classify_periods(self, periods):
        """Classify periods as historical or forecast"""
        # Simple heuristic: assume first 3 periods are historical, rest are forecast
        return {
            'historical': periods[:3] if len(periods) >= 3 else periods,
            'forecast': periods[3:] if len(periods) > 3 else []
        }
