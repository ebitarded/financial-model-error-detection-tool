"""
Imbalance Analyzer - Traces balance sheet imbalances to specific cells and formulas
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any
from modules.excel_model import ExcelModel
import re

class ImbalanceAnalyzer:
    """Analyzes balance sheet imbalances to identify exact source cells and formulas"""
    
    def __init__(self, excel_model: ExcelModel):
        self.excel_model = excel_model
        self.tolerance = 1  # $1 tolerance for rounding differences
    
    def analyze_imbalance_sources(self, balance_results: Dict[str, Dict], statements: Dict[str, pd.DataFrame]) -> Dict[str, Dict]:
        """Analyze each period's imbalance to find exact source cells and formulas"""
        detailed_analysis = {}
        
        # Map DataFrames to Excel cells
        mappings = self.excel_model.map_dataframe_to_excel(statements)
        
        # Parse formulas to understand dependencies
        formula_deps = self.excel_model.parse_formulas()
        
        for period, balance_result in balance_results.items():
            if not balance_result['is_balanced']:
                analysis = self._analyze_period_imbalance(
                    period, balance_result, mappings, formula_deps, statements
                )
                detailed_analysis[period] = analysis
        
        return detailed_analysis
    
    def _analyze_period_imbalance(self, period: str, balance_result: Dict, 
                                mappings: Dict, formula_deps: Dict, 
                                statements: Dict[str, pd.DataFrame]) -> Dict:
        """Analyze imbalance for a specific period"""
        analysis = {
            'period': period,
            'total_imbalance': balance_result['imbalance'],
            'root_causes': [],
            'formula_issues': [],
            'missing_components': [],
            'extra_components': [],
            'sign_errors': [],
            'broken_links': [],
            'total_cells': {}
        }
        
        if 'balance_sheet' not in mappings:
            analysis['root_causes'].append("Cannot map balance sheet to Excel cells")
            return analysis
        
        # Find total cells for Assets, Liabilities, and Equity
        total_cells = self._find_total_cells_for_period(period, mappings['balance_sheet'])
        analysis['total_cells'] = total_cells
        
        # Analyze each total cell and its components
        for total_type, cell_info in total_cells.items():
            if cell_info:
                components_analysis = self._analyze_total_components(
                    total_type, cell_info, period, mappings, formula_deps
                )
                analysis['root_causes'].extend(components_analysis['issues'])
                analysis['formula_issues'].extend(components_analysis['formula_issues'])
                analysis['missing_components'].extend(components_analysis['missing'])
                analysis['extra_components'].extend(components_analysis['extra'])
                analysis['sign_errors'].extend(components_analysis['sign_errors'])
        
        # Check for broken cross-sheet links
        broken_links = self._check_broken_links(total_cells, formula_deps)
        analysis['broken_links'] = broken_links
        
        # Reconcile findings to imbalance amount
        analysis['reconciliation'] = self._reconcile_findings_to_imbalance(analysis, balance_result)
        
        return analysis
    
    def _find_total_cells_for_period(self, period: str, balance_mapping: Dict) -> Dict[str, Dict]:
        """Find the total cells for Assets, Liabilities, and Equity for a specific period"""
        total_cells = {}
        sheet_name = balance_mapping['sheet_name']
        
        # Look for total line items in the mapping
        total_keywords = {
            'total_assets': ['total assets', 'total asset'],
            'total_liabilities': ['total liabilities', 'total liability', 'total liab'],
            'total_equity': ['total equity', 'total stockholders equity', 'total shareholders equity', 'total stockholder equity']
        }
        
        for total_type, keywords in total_keywords.items():
            for (account, per), cell_ref in balance_mapping['mapping'].items():
                if str(per).strip() == str(period).strip():
                    account_lower = str(account).lower().strip()
                    
                    if any(keyword in account_lower for keyword in keywords):
                        cell_info = self.excel_model.get_cell_info(sheet_name, cell_ref)
                        if cell_info:
                            total_cells[total_type] = {
                                'cell_ref': f"{sheet_name}!{cell_ref}",
                                'value': cell_info['value'],
                                'formula': cell_info['formula'],
                                'account_name': account
                            }
                        break
        
        return total_cells
    
    def _analyze_total_components(self, total_type: str, cell_info: Dict, period: str, 
                                mappings: Dict, formula_deps: Dict) -> Dict:
        """Analyze the components of a total cell to find issues"""
        analysis = {
            'issues': [],
            'formula_issues': [],
            'missing': [],
            'extra': [],
            'sign_errors': []
        }
        
        cell_ref = cell_info['cell_ref']
        formula = cell_info['formula']
        
        if not formula:
            # Hard-coded total - check against sum of components
            expected_components = self._get_expected_components(total_type, period, mappings)
            actual_value = cell_info['value']
            expected_value = sum(comp['value'] for comp in expected_components if comp['value'])
            
            if abs(actual_value - expected_value) > self.tolerance:
                analysis['issues'].append({
                    'type': 'Hard-coded Total',
                    'cell': cell_ref,
                    'description': f'Total is hard-coded at {actual_value:,.0f} but components sum to {expected_value:,.0f}',
                    'difference': actual_value - expected_value,
                    'suggested_fix': f'Replace hard-coded value with formula =SUM(component_range)'
                })
        else:
            # Formula-driven total - analyze formula components
            formula_analysis = self._analyze_formula_components(
                cell_ref, formula, total_type, period, mappings, formula_deps
            )
            analysis.update(formula_analysis)
        
        return analysis
    
    def _analyze_formula_components(self, cell_ref: str, formula: str, total_type: str, 
                                  period: str, mappings: Dict, formula_deps: Dict) -> Dict:
        """Analyze a formula to identify missing or extra components"""
        analysis = {
            'issues': [],
            'formula_issues': [],
            'missing': [],
            'extra': [],
            'sign_errors': []
        }
        
        # Get expected components for this total type
        expected_components = self._get_expected_components(total_type, period, mappings)
        expected_cells = {comp['cell_ref'] for comp in expected_components if comp['cell_ref']}
        
        # Get actual components referenced in formula
        referenced_cells = formula_deps.get(cell_ref, [])
        actual_cells = set(referenced_cells)
        
        # Find missing components
        missing_cells = expected_cells - actual_cells
        for missing_cell in missing_cells:
            comp_info = next((comp for comp in expected_components if comp['cell_ref'] == missing_cell), None)
            if comp_info and comp_info['value'] != 0:
                analysis['missing'].append({
                    'cell': missing_cell,
                    'account': comp_info['account_name'],
                    'value': comp_info['value'],
                    'impact': f"Missing ${comp_info['value']:,.0f} from total"
                })
        
        # Find extra components (referenced but not expected)
        extra_cells = actual_cells - expected_cells
        for extra_cell in extra_cells:
            # Get value from Excel model
            sheet_name, cell_addr = extra_cell.split('!') if '!' in extra_cell else ('', extra_cell)
            cell_info = self.excel_model.get_cell_info(sheet_name, cell_addr)
            if cell_info and cell_info['value'] != 0:
                try:
                    value = float(cell_info['value']) if cell_info['value'] else 0
                except (ValueError, TypeError):
                    value = 0
                
                analysis['extra'].append({
                    'cell': extra_cell,
                    'value': value,
                    'impact': f"Extra ${value:,.0f} included in total"
                })
        
        # Check for sign errors in formula
        sign_errors = self._detect_sign_errors(formula, referenced_cells)
        analysis['sign_errors'] = sign_errors
        
        # Summary issue
        if missing_cells or extra_cells or sign_errors:
            missing_amount = sum(comp['value'] for comp in analysis['missing'])
            extra_amount = sum(comp['value'] for comp in analysis['extra'])
            
            analysis['issues'].append({
                'type': 'Formula Component Issues',
                'cell': cell_ref,
                'formula': formula,
                'description': f'Formula issues detected: {len(missing_cells)} missing, {len(extra_cells)} extra components',
                'missing_amount': missing_amount,
                'extra_amount': extra_amount,
                'net_impact': missing_amount - extra_amount,
                'suggested_fix': self._suggest_formula_fix(missing_cells, extra_cells, formula)
            })
        
        return analysis
    
    def _get_expected_components(self, total_type: str, period: str, mappings: Dict) -> List[Dict]:
        """Get expected component cells for a total based on financial statement structure"""
        components = []
        
        if 'balance_sheet' not in mappings:
            return components
        
        balance_mapping = mappings['balance_sheet']
        sheet_name = balance_mapping['sheet_name']
        
        # Define component keywords for each total type
        component_keywords = {
            'total_assets': [
                'cash', 'accounts receivable', 'inventory', 'current assets',
                'property plant equipment', 'ppe', 'fixed assets', 'intangible assets'
            ],
            'total_liabilities': [
                'accounts payable', 'accrued', 'current liabilities',
                'long term debt', 'debt', 'deferred tax'
            ],
            'total_equity': [
                'common stock', 'retained earnings', 'equity', 'stockholders equity'
            ]
        }
        
        keywords = component_keywords.get(total_type, [])
        
        for (account, per), cell_ref in balance_mapping['mapping'].items():
            if str(per).strip() == str(period).strip():
                account_lower = str(account).lower().strip()
                
                # Check if this account is a component of the total
                if any(keyword in account_lower for keyword in keywords):
                    # Exclude other total lines
                    if not any(total_word in account_lower for total_word in ['total', 'sum']):
                        cell_info = self.excel_model.get_cell_info(sheet_name, cell_ref)
                        if cell_info:
                            components.append({
                                'account_name': account,
                                'cell_ref': f"{sheet_name}!{cell_ref}",
                                'value': cell_info['value'] if isinstance(cell_info['value'], (int, float)) else 0
                            })
        
        return components
    
    def _detect_sign_errors(self, formula: str, referenced_cells: List[str]) -> List[Dict]:
        """Detect potential sign errors in formulas"""
        sign_errors = []
        
        # Look for explicit negative signs or subtraction where addition expected
        if '-' in formula and 'SUM' in formula.upper():
            # Check if there are cells being subtracted that should be added
            subtraction_pattern = r'-\s*([A-Z]+\d+)'
            matches = re.findall(subtraction_pattern, formula)
            
            for match in matches:
                sign_errors.append({
                    'type': 'Potential Sign Error',
                    'description': f'Cell {match} is subtracted in formula, check if this is intentional',
                    'formula_snippet': formula,
                    'suggested_fix': 'Verify if subtraction is correct or should be addition'
                })
        
        return sign_errors
    
    def _suggest_formula_fix(self, missing_cells: set, extra_cells: set, current_formula: str) -> str:
        """Suggest a fix for formula issues"""
        suggestions = []
        
        if missing_cells:
            suggestions.append(f"Add missing cells: {', '.join(missing_cells)}")
        
        if extra_cells:
            suggestions.append(f"Remove extra cells: {', '.join(extra_cells)}")
        
        if suggestions:
            return "; ".join(suggestions)
        
        return "Review formula components against expected balance sheet structure"
    
    def _check_broken_links(self, total_cells: Dict, formula_deps: Dict) -> List[Dict]:
        """Check for broken cross-sheet links"""
        broken_links = []
        
        for total_type, cell_info in total_cells.items():
            if not cell_info or not cell_info.get('formula'):
                continue
            
            cell_ref = cell_info['cell_ref']
            referenced_cells = formula_deps.get(cell_ref, [])
            
            for ref_cell in referenced_cells:
                # Check if referenced cell exists and has a value
                if '!' in ref_cell:
                    sheet_name, cell_addr = ref_cell.split('!')
                    cell_data = self.excel_model.get_cell_info(sheet_name, cell_addr)
                    
                    if not cell_data or cell_data['value'] in [None, '', '#REF!', '#VALUE!', '#N/A']:
                        broken_links.append({
                            'total_cell': cell_ref,
                            'broken_reference': ref_cell,
                            'error_type': 'Missing or Error Cell',
                            'description': f'Reference to {ref_cell} appears to be broken or empty',
                            'suggested_fix': f'Check if {ref_cell} should contain a value or formula'
                        })
        
        return broken_links
    
    def _reconcile_findings_to_imbalance(self, analysis: Dict, balance_result: Dict) -> Dict:
        """Reconcile identified issues to the reported imbalance amount"""
        total_imbalance = balance_result['imbalance']
        
        # Sum up all identified impacts
        missing_impact = sum(item['value'] for item in analysis['missing_components'])
        extra_impact = sum(item['value'] for item in analysis['extra_components'])
        
        identified_impact = missing_impact - extra_impact
        unexplained_imbalance = total_imbalance - identified_impact
        
        return {
            'total_imbalance': total_imbalance,
            'identified_missing': missing_impact,
            'identified_extra': extra_impact,
            'identified_net_impact': identified_impact,
            'unexplained_amount': unexplained_imbalance,
            'explanation_percentage': abs(identified_impact / total_imbalance * 100) if total_imbalance != 0 else 0,
            'needs_further_investigation': abs(unexplained_imbalance) > self.tolerance
        }
    
    def generate_actionable_fixes(self, detailed_analysis: Dict) -> Dict[str, List[Dict]]:
        """Generate specific, actionable fixes for each identified issue"""
        actionable_fixes = {}
        
        for period, analysis in detailed_analysis.items():
            fixes = []
            
            # Fixes for missing components
            for missing in analysis['missing_components']:
                fixes.append({
                    'priority': 'High',
                    'type': 'Add Missing Component',
                    'description': f"Add {missing['account']} ({missing['cell']}) to total formula",
                    'cell_to_fix': analysis['total_cells'].get('total_assets', {}).get('cell_ref', 'Unknown'),
                    'specific_action': f"Include +{missing['cell']} in the SUM formula",
                    'expected_impact': f"Will reduce imbalance by ${missing['value']:,.0f}"
                })
            
            # Fixes for extra components
            for extra in analysis['extra_components']:
                fixes.append({
                    'priority': 'High',
                    'type': 'Remove Extra Component',
                    'description': f"Remove incorrect reference {extra['cell']} from total formula",
                    'cell_to_fix': analysis['total_cells'].get('total_assets', {}).get('cell_ref', 'Unknown'),
                    'specific_action': f"Remove {extra['cell']} from the SUM formula",
                    'expected_impact': f"Will change imbalance by ${extra['value']:,.0f}"
                })
            
            # Fixes for broken links
            for broken in analysis['broken_links']:
                fixes.append({
                    'priority': 'Critical',
                    'type': 'Fix Broken Reference',
                    'description': f"Fix broken reference {broken['broken_reference']}",
                    'cell_to_fix': broken['broken_reference'],
                    'specific_action': broken['suggested_fix'],
                    'expected_impact': "Will resolve formula error"
                })
            
            actionable_fixes[period] = fixes
        
        return actionable_fixes