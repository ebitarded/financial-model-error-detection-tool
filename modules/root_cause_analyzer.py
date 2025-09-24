"""
Root Cause Analyzer - Forensic analysis to find the original source of balance sheet imbalances
"""

import pandas as pd
import numpy as np
import openpyxl
from typing import Dict, List, Tuple, Optional, Any
import re
from io import BytesIO

class RootCauseAnalyzer:
    """Performs forensic analysis to trace balance sheet imbalances to their root cause"""
    
    def __init__(self):
        self.workbook_formulas = None
        self.workbook_values = None
        self.tolerance = 1
    
    def analyze_root_causes(self, balance_results: Dict[str, Dict], 
                          excel_file_path: Optional[str] = None, 
                          excel_bytes: Optional[bytes] = None) -> Dict[str, Dict]:
        """
        Perform deep forensic analysis to find root causes of imbalances
        
        Args:
            balance_results: Results from balance verification
            excel_file_path: Path to Excel file
            excel_bytes: Excel file as bytes
            
        Returns:
            Dict with detailed root cause analysis for each imbalanced period
        """
        if not self._load_excel_workbooks(excel_file_path, excel_bytes):
            return {}
        
        root_causes = {}
        
        # Find balance sheet and P&L sheets
        bs_sheet_name = self._find_balance_sheet()
        pl_sheet_name = self._find_pl_sheet()
        
        if not bs_sheet_name:
            return {"error": "Could not find balance sheet in Excel file"}
        
        # Analyze each imbalanced period
        for period, balance_data in balance_results.items():
            if not balance_data.get('is_balanced', True):
                analysis = self._analyze_period_root_cause(
                    period, balance_data, bs_sheet_name, pl_sheet_name
                )
                root_causes[period] = analysis
        
        return root_causes
    
    def _load_excel_workbooks(self, file_path: str = None, excel_bytes: bytes = None) -> bool:
        """Load Excel workbooks for both formulas and values"""
        try:
            if file_path:
                self.workbook_formulas = openpyxl.load_workbook(file_path, data_only=False)
                self.workbook_values = openpyxl.load_workbook(file_path, data_only=True)
            elif excel_bytes:
                self.workbook_formulas = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=False)
                self.workbook_values = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
            else:
                return False
            return True
        except Exception as e:
            print(f"Error loading workbook: {e}")
            return False
    
    def _find_balance_sheet(self) -> Optional[str]:
        """Find the balance sheet tab"""
        for sheet_name in self.workbook_formulas.sheetnames:
            if any(keyword in sheet_name.lower() for keyword in ['balance', 'sheet']):
                return sheet_name
        return None
    
    def _find_pl_sheet(self) -> Optional[str]:
        """Find the P&L sheet tab"""
        for sheet_name in self.workbook_formulas.sheetnames:
            if any(keyword in sheet_name.lower() for keyword in ['p&l', 'profit', 'loss', 'income']):
                return sheet_name
        return None
    
    def _analyze_period_root_cause(self, period: str, balance_data: Dict, 
                                 bs_sheet_name: str, pl_sheet_name: str) -> Dict:
        """Analyze root cause for a specific period"""
        analysis = {
            'period': period,
            'imbalance_amount': balance_data.get('imbalance', 0),
            'root_cause_type': 'Unknown',
            'specific_issues': [],
            'formula_problems': [],
            'cell_references': [],
            'actionable_fixes': [],
            'explanation': '',
            'confidence_level': 'Low',
            'circular_references': None
        }
        
        # Find total cells for this period
        total_cells = self._find_total_cells_for_period(period, bs_sheet_name)
        
        if not total_cells or not any(total_cells.values()):
            analysis['explanation'] = "Could not locate total cells for this period"
            return analysis
        
        # Build dependency graph and detect circular references
        dependency_graph = self._build_dependency_graph()
        circular_chains = self._detect_circular_references(dependency_graph)
        circular_analysis = self._analyze_circular_references(circular_chains, total_cells)
        
        analysis['circular_references'] = circular_analysis
        
        # Analyze formulas in total cells
        formula_analysis = self._analyze_total_formulas(
            total_cells, period, bs_sheet_name, pl_sheet_name
        )
        
        analysis.update(formula_analysis)
        
        # STEP 1: Check for formula changes that triggered circular references
        trigger_changes = self._identify_trigger_changes(period, bs_sheet_name)
        
        if trigger_changes:
            # Found specific formula changes - prioritize this as the root cause
            primary_change = trigger_changes[0]
            
            analysis.update({
                'root_cause_type': 'Triggering Formula Change',
                'confidence_level': 'Very High',
                'explanation': f"Critical formula change detected in {primary_change['period']}: "
                              f"{primary_change['row_label']} formula changed from "
                              f"'{primary_change['formula_change']['old_formula']}' to "
                              f"'{primary_change['formula_change']['new_formula']}' creating a "
                              f"Balance Sheet ↔ Cash Flow circular reference.",
                'specific_issues': [
                    f"Formula changed in {primary_change.get('cell_ref', 'Unknown cell')}: {primary_change['row_label']}",
                    f"Old formula: {primary_change['formula_change']['old_formula']}",
                    f"New formula: {primary_change['formula_change']['new_formula']}",
                    f"Added cross-sheet references: {', '.join(primary_change['cash_flow_refs'])}",
                    "Creates circular dependency: Balance Sheet → Cash Flow → Balance Sheet"
                ],
                'actionable_fixes': [{
                    'priority': 'CRITICAL',
                    'action': f"Revert formula in {primary_change.get('cell_ref', 'Unknown cell')}",
                    'description': f"Change {primary_change['row_label']} back to previous formula or break circular reference",
                    'example': f"Change from '{primary_change['formula_change']['new_formula']}' back to '{primary_change['formula_change']['old_formula']}' or reference inputs instead of calculated outputs",
                    'expected_result': 'Eliminate circular calculation loop and restore balance'
                }],
                'trigger_formula_change': primary_change
            })
            
            return analysis
        
        # Fallback to existing analysis if no trigger changes found
        # Determine root cause type and generate fixes including circular references
        analysis = self._classify_root_cause(analysis, formula_analysis, circular_analysis)
        
        return analysis
    
    def _find_total_cells_for_period(self, period: str, sheet_name: str) -> Dict[str, Dict]:
        """Find the total cells (Assets, Liabilities+Equity) for a specific period using robust detection"""
        total_cells = {
            'total_assets': None,
            'total_liabilities_equity': None
        }
        
        if not self.workbook_formulas or sheet_name not in self.workbook_formulas.sheetnames:
            return total_cells
        
        ws_formulas = self.workbook_formulas[sheet_name]
        ws_values = self.workbook_values[sheet_name]
        
        # Find the column for this period using robust search
        period_col = self._find_period_column(period, ws_values)
        if not period_col:
            return total_cells
        
        # Search all columns for account labels using regex patterns
        label_col = self._find_account_label_column(ws_values)
        if not label_col:
            return total_cells
        
        # Look for total patterns in the label column
        assets_patterns = [
            r"^Total\s+Assets?$",
            r"^TOTAL\s+ASSETS?$", 
            r"^Total\s+Assets?\s*$",
            r"Assets?\s+Total$"
        ]
        
        liab_equity_patterns = [
            r"^Total\s+Liabilities?\s+and\s+Equity$",
            r"^Total\s+Liabilities?\s+and\s+Stockholders?\s+Equity$",
            r"^TOTAL\s+LIABILITIES?\s+AND\s+EQUITY$",
            r"^Total\s+Liab\.?\s+and\s+Equity$",
            r"^Total\s+Liabilities?\s+&\s+Equity$"
        ]
        
        # Scan for total cells
        for row in range(1, 100):  # Check more rows to handle various layouts
            try:
                label_cell = ws_values.cell(row, label_col).value
                if not label_cell:
                    continue
                    
                label = str(label_cell).strip()
                
                # Check for Total Assets
                for pattern in assets_patterns:
                    if re.match(pattern, label, re.IGNORECASE):
                        value_cell = ws_values.cell(row, period_col)
                        formula_cell = ws_formulas.cell(row, period_col)
                        total_cells['total_assets'] = {
                            'cell_ref': f"{self._col_num_to_letter(period_col)}{row}",
                            'value': value_cell.value or 0,
                            'formula': formula_cell.value if hasattr(formula_cell, 'value') else None,
                            'row': row,
                            'col': period_col
                        }
                        break
                
                # Check for Total Liabilities and Equity
                for pattern in liab_equity_patterns:
                    if re.match(pattern, label, re.IGNORECASE):
                        value_cell = ws_values.cell(row, period_col)
                        formula_cell = ws_formulas.cell(row, period_col)
                        total_cells['total_liabilities_equity'] = {
                            'cell_ref': f"{self._col_num_to_letter(period_col)}{row}",
                            'value': value_cell.value or 0,
                            'formula': formula_cell.value if hasattr(formula_cell, 'value') else None,
                            'row': row,
                            'col': period_col
                        }
                        break
                        
            except Exception as e:
                continue  # Skip problematic cells
        
        return total_cells
    
    def _map_period_to_column(self, period: str, sheet_name: str) -> Optional[int]:
        """Map period string to Excel column number"""
        sheet_values = self.workbook_values[sheet_name]
        
        # Look for period in header rows
        for row in range(1, min(5, sheet_values.max_row + 1)):
            for col in range(1, sheet_values.max_column + 1):
                cell_value = sheet_values.cell(row=row, column=col).value
                if cell_value and str(cell_value).strip() == str(period).strip():
                    return col
        
        return None
    
    def _find_period_column(self, period: str, worksheet) -> Optional[int]:
        """Robust period column detection that handles various header layouts"""
        # Check more rows for headers (up to row 10)
        for row in range(1, 11):
            for col in range(1, 30):  # Check up to column AD
                try:
                    cell_value = worksheet.cell(row, col).value
                    if cell_value:
                        cell_str = str(cell_value).strip()
                        # Exact match
                        if cell_str == period:
                            return col
                        # Partial match for formatted periods
                        if period in cell_str or cell_str in period:
                            # Additional validation to avoid false positives
                            if len(cell_str) <= len(period) + 5:  # Allow some formatting
                                return col
                except Exception:
                    continue
        return None
    
    def _find_account_label_column(self, worksheet) -> Optional[int]:
        """Find the column containing account labels by scanning for Total Assets pattern"""
        assets_indicators = ["Total Assets", "TOTAL ASSETS", "Assets", "Cash", "Current Assets"]
        
        # Scan multiple columns to find the one with account labels
        for col in range(1, 10):  # Check first 10 columns
            found_indicators = 0
            for row in range(1, 100):
                try:
                    cell_value = worksheet.cell(row, col).value
                    if cell_value:
                        cell_str = str(cell_value).strip()
                        for indicator in assets_indicators:
                            if indicator.lower() in cell_str.lower():
                                found_indicators += 1
                                break
                        
                        # If we find multiple financial statement indicators, this is likely the label column
                        if found_indicators >= 2:
                            return col
                except Exception:
                    continue
        
        # Fallback: assume column C (3) based on common layouts
        return 3
    
    def _col_num_to_letter(self, col_num: int) -> str:
        """Convert column number to Excel letter (1->A, 2->B, etc.)"""
        result = ""
        while col_num > 0:
            col_num -= 1
            result = chr(col_num % 26 + ord('A')) + result
            col_num //= 26
        return result
    
    def _build_dependency_graph(self) -> Dict[str, List[str]]:
        """Build a dependency graph from all formulas in the workbook"""
        dependency_graph = {}
        
        if not self.workbook_formulas:
            return dependency_graph
        
        # Process all sheets
        for sheet_name in self.workbook_formulas.sheetnames:
            ws = self.workbook_formulas[sheet_name]
            
            # Scan all cells for formulas
            for row in range(1, ws.max_row + 1):
                for col in range(1, ws.max_column + 1):
                    cell = ws.cell(row, col)
                    if cell.value and isinstance(cell.value, str) and cell.value.startswith('='):
                        cell_ref = f"{sheet_name}!{self._col_num_to_letter(col)}{row}"
                        referenced_cells = self._parse_formula_references(cell.value, sheet_name)
                        
                        if referenced_cells:
                            dependency_graph[cell_ref] = referenced_cells
        
        return dependency_graph
    
    def _parse_formula_references(self, formula: str, current_sheet: str) -> List[str]:
        """Parse a formula to extract all cell references"""
        references = []
        
        # Remove the = sign
        formula_content = formula[1:] if formula.startswith('=') else formula
        
        # Patterns for cell references
        patterns = [
            r"'([^']+)'!([A-Z]+\d+)",  # 'Sheet Name'!A1
            r"([A-Z][A-Za-z\s\(\)]*[A-Za-z\d\(\)])!([A-Z]+\d+)",  # Sheet!A1 (sheet names without quotes)
            r"([A-Z]+\d+)",  # A1 (same sheet reference)
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, formula_content)
            for match in matches:
                if isinstance(match, tuple):
                    if len(match) == 2:  # Sheet!Cell format
                        sheet_name, cell_ref = match
                        # Normalize sheet name
                        sheet_name = sheet_name.strip("'\"")
                        references.append(f"{sheet_name}!{cell_ref}")
                    else:  # Just cell reference (same sheet)
                        cell_ref = match[0] if isinstance(match[0], str) else str(match)
                        references.append(f"{current_sheet}!{cell_ref}")
                else:  # Single cell reference
                    references.append(f"{current_sheet}!{match}")
        
        return references
    
    def _detect_circular_references(self, dependency_graph: Dict[str, List[str]]) -> List[Dict]:
        """Detect circular references using DFS with recursion stack"""
        circular_chains = []
        visited = set()
        
        def dfs(cell_ref: str, path: List[str], recursion_stack: set):
            """DFS to detect cycles - collect all cycles, don't early return"""
            if cell_ref in recursion_stack:
                # Found a cycle! Extract the circular path
                try:
                    cycle_start = path.index(cell_ref)
                    cycle_path = path[cycle_start:] + [cell_ref]
                    
                    # Avoid duplicate cycles
                    cycle_signature = tuple(sorted(cycle_path[:-1]))  # Exclude duplicate last element
                    if not any(tuple(sorted(chain['cycle_path'][:-1])) == cycle_signature 
                             for chain in circular_chains):
                        circular_chains.append({
                            'cycle_path': cycle_path,
                            'cycle_length': len(cycle_path) - 1,
                            'involves_sheets': list(set(ref.split('!')[0] for ref in cycle_path))
                        })
                except ValueError:
                    # cell_ref not in path (shouldn't happen, but handle gracefully)
                    pass
                return  # Don't continue exploring from this cycle
            
            if cell_ref in visited:
                return
            
            visited.add(cell_ref)
            recursion_stack_copy = recursion_stack.copy()
            recursion_stack_copy.add(cell_ref)
            
            # Explore dependencies
            if cell_ref in dependency_graph:
                for dependent in dependency_graph[cell_ref]:
                    dfs(dependent, path + [cell_ref], recursion_stack_copy)
        
        # Start DFS from each unvisited cell
        for cell_ref in dependency_graph:
            if cell_ref not in visited:
                dfs(cell_ref, [], set())
        
        return circular_chains
    
    def _analyze_circular_references(self, circular_chains: List[Dict], 
                                   total_cells: Dict[str, Dict]) -> Dict:
        """Analyze circular references and their impact on totals"""
        analysis = {
            'circular_references_found': len(circular_chains) > 0,
            'circular_chains': circular_chains,
            'impacted_totals': [],
            'severity': 'NONE'
        }
        
        if not circular_chains:
            return analysis
        
        # Check if any circular chains involve total cells
        total_cell_refs = []
        for total_type, cell_info in total_cells.items():
            if cell_info and cell_info.get('cell_ref'):
                # Assume current sheet is balance sheet for total cells
                sheet_names = list(self.workbook_formulas.sheetnames)
                bs_sheet = self._find_balance_sheet()
                if bs_sheet:
                    total_cell_refs.append(f"{bs_sheet}!{cell_info['cell_ref']}")
        
        severity_levels = {'NONE': 0, 'LOW': 1, 'MEDIUM': 2, 'HIGH': 3, 'CRITICAL': 4}
        max_severity = 'NONE'
        
        for chain in circular_chains:
            cycle_path = chain['cycle_path']
            
            # Check if this cycle involves any total cells
            involved_totals = []
            for total_ref in total_cell_refs:
                if total_ref in cycle_path:
                    involved_totals.append(total_ref)
            
            if involved_totals:
                analysis['impacted_totals'].extend(involved_totals)
                
                # Determine severity based on cycle characteristics
                if len(chain['involves_sheets']) > 1:
                    # Cross-sheet circular reference is critical
                    severity = 'CRITICAL'
                elif len(cycle_path) > 5:
                    # Long cycles are high severity
                    severity = 'HIGH'
                else:
                    severity = 'MEDIUM'
                
                if severity_levels[severity] > severity_levels[max_severity]:
                    max_severity = severity
                
                # Add details about this specific circular chain
                chain['impacted_totals'] = involved_totals
                chain['severity'] = severity
                chain['description'] = self._describe_circular_chain(cycle_path)
        
        analysis['severity'] = max_severity
        return analysis
    
    def _describe_circular_chain(self, cycle_path: List[str]) -> str:
        """Create a human-readable description of a circular reference chain"""
        if len(cycle_path) < 2:
            return "Invalid circular reference"
        
        # Format the chain description
        chain_parts = []
        for i, cell_ref in enumerate(cycle_path[:-1]):  # Exclude the duplicate last element
            next_ref = cycle_path[i + 1]
            chain_parts.append(f"{cell_ref} → {next_ref}")
        
        return f"Circular chain: {' → '.join(cycle_path[:-1])} → {cycle_path[0]}"
    
    def _analyze_total_formulas(self, total_cells: Dict[str, str], period: str,
                              bs_sheet_name: str, pl_sheet_name: str) -> Dict:
        """Analyze the formulas in total cells to find issues"""
        analysis = {
            'formula_problems': [],
            'cell_references': [],
            'cross_sheet_references': [],
            'frozen_ratios': [],
            'incorrect_calculations': []
        }
        
        bs_formulas = self.workbook_formulas[bs_sheet_name]
        bs_values = self.workbook_values[bs_sheet_name]
        
        for total_type, cell_ref in total_cells.items():
            formula_cell = bs_formulas[cell_ref]
            value_cell = bs_values[cell_ref]
            
            formula = formula_cell.value
            value = value_cell.value
            
            if formula and isinstance(formula, str) and formula.startswith('='):
                # Analyze this formula
                formula_issues = self._analyze_single_formula(
                    formula, cell_ref, total_type, period, bs_sheet_name, pl_sheet_name
                )
                
                analysis['formula_problems'].extend(formula_issues['problems'])
                analysis['cell_references'].extend(formula_issues['references'])
                analysis['cross_sheet_references'].extend(formula_issues['cross_sheet'])
                analysis['frozen_ratios'].extend(formula_issues['frozen_ratios'])
                analysis['incorrect_calculations'].extend(formula_issues['incorrect_calcs'])
        
        return analysis
    
    def _analyze_single_formula(self, formula: str, cell_ref: str, total_type: str,
                               period: str, bs_sheet_name: str, pl_sheet_name: str) -> Dict:
        """Analyze a single formula for issues"""
        issues = {
            'problems': [],
            'references': [],
            'cross_sheet': [],
            'frozen_ratios': [],
            'incorrect_calcs': []
        }
        
        # Check if this is a P&L multiplier formula
        if '*' in formula and pl_sheet_name and pl_sheet_name.replace(' ', '') in formula.replace(' ', ''):
            # This is the smoking gun - balance sheet total calculated from P&L
            parts = formula.replace('=', '').split('*')
            if len(parts) == 2:
                driver_ref = parts[0].strip()
                pl_ref = parts[1].strip()
                
                # Analyze the driver cell
                driver_analysis = self._analyze_driver_cell(driver_ref, bs_sheet_name, period)
                
                issues['problems'].append({
                    'type': 'Balance Sheet calculated from P&L',
                    'severity': 'CRITICAL',
                    'description': f'{total_type} calculated as {driver_ref} × {pl_ref}',
                    'cell': f'{bs_sheet_name}!{cell_ref}',
                    'formula': formula,
                    'issue': 'Balance sheet totals should be SUM of components, not P&L multipliers'
                })
                
                issues['cross_sheet'].append({
                    'from_cell': f'{bs_sheet_name}!{cell_ref}',
                    'to_sheet': pl_sheet_name,
                    'reference': pl_ref,
                    'type': 'Inappropriate cross-sheet calculation'
                })
                
                if driver_analysis['is_frozen']:
                    issues['frozen_ratios'].append({
                        'cell': f'{bs_sheet_name}!{driver_ref}',
                        'formula': driver_analysis['formula'],
                        'description': f'Ratio frozen at historical average: {driver_analysis["formula"]}',
                        'impact': 'Prevents balance sheet from adjusting to changing business conditions'
                    })
                
                issues['incorrect_calcs'].append({
                    'cell': f'{bs_sheet_name}!{cell_ref}',
                    'current_method': 'P&L multiplier',
                    'correct_method': 'SUM of balance sheet components',
                    'explanation': 'Balance sheets must balance by accounting identity, not by arbitrary ratios'
                })
        
        return issues
    
    def _analyze_driver_cell(self, driver_ref: str, sheet_name: str, period: str) -> Dict:
        """Analyze a driver/ratio cell to see if it's frozen"""
        analysis = {'is_frozen': False, 'formula': None, 'type': 'Unknown'}
        
        try:
            formulas_sheet = self.workbook_formulas[sheet_name]
            driver_formula = formulas_sheet[driver_ref].value
            
            analysis['formula'] = driver_formula
            
            if driver_formula and isinstance(driver_formula, str):
                if 'AVERAGE' in driver_formula.upper():
                    # Check if it's averaging historical periods
                    if ':' in driver_formula:
                        analysis['is_frozen'] = True
                        analysis['type'] = 'Historical average'
                
                elif '=' in driver_formula and len(driver_formula.split('=')) == 2:
                    # Simple reference to another cell
                    ref_cell = driver_formula.replace('=', '').strip()
                    # Check if the referenced cell is also frozen
                    ref_analysis = self._analyze_driver_cell(ref_cell, sheet_name, period)
                    analysis['is_frozen'] = ref_analysis['is_frozen']
                    analysis['type'] = f'Reference to {ref_analysis["type"]}'
        
        except Exception:
            pass
        
        return analysis
    
    def _classify_root_cause(self, analysis: Dict, formula_analysis: Dict, 
                           circular_analysis: Dict = None) -> Dict:
        """Classify the root cause and generate actionable fixes"""
        
        # Check for circular references (highest priority for critical imbalances)
        if circular_analysis and circular_analysis.get('circular_references_found'):
            if circular_analysis.get('severity') == 'CRITICAL':
                analysis['root_cause_type'] = 'Circular Reference Chain'
                analysis['confidence_level'] = 'Very High'
                
                chains = circular_analysis.get('circular_chains', [])
                critical_chains = [c for c in chains if c.get('severity') == 'CRITICAL']
                
                if critical_chains:
                    main_chain = critical_chains[0]
                    analysis['explanation'] = (
                        f"Critical circular reference detected: {main_chain.get('description', 'Unknown chain')}. "
                        f"This creates infinite calculation loops causing massive value explosions. "
                        f"The chain involves {len(main_chain.get('involves_sheets', []))} sheets and "
                        f"directly impacts balance sheet totals."
                    )
                    
                    analysis['specific_issues'] = [
                        f"Circular reference chain: {main_chain.get('description', 'Unknown')}",
                        f"Chain involves {len(main_chain.get('involves_sheets', []))} worksheets",
                        f"Total cells directly affected: {len(circular_analysis.get('impacted_totals', []))}",
                        "Causes explosive growth in calculated values",
                        "Violates fundamental Excel calculation principles"
                    ]
                    
                    # Generate specific fixes for circular references
                    cycle_path = main_chain.get('cycle_path', [])
                    analysis['actionable_fixes'] = []
                    
                    for i, cell_ref in enumerate(cycle_path[:-1]):  # Exclude duplicate last element
                        next_cell = cycle_path[i + 1] if i + 1 < len(cycle_path) else cycle_path[0]
                        analysis['actionable_fixes'].append({
                            'priority': 'CRITICAL',
                            'action': f'Break circular reference in {cell_ref}',
                            'description': f'Remove or replace formula that references {next_cell}',
                            'example': f'Change formula in {cell_ref} to use SUM() or direct values instead of referencing {next_cell}',
                            'expected_result': 'Eliminate circular calculation loop'
                        })
                    
                    # Add general fix for balance sheet design
                    analysis['actionable_fixes'].append({
                        'priority': 'HIGH',
                        'action': 'Implement proper balance sheet structure',
                        'description': 'Replace cross-sheet total references with component summation',
                        'example': 'Use =SUM(range_of_actual_assets) instead of referencing other sheets',
                        'expected_result': 'Self-contained balance sheet that balances by design'
                    })
        
        # Check for P&L multiplier issues (high priority)
        elif pl_multiplier_issues := [p for p in formula_analysis['formula_problems'] 
                                     if p.get('type') == 'Balance Sheet calculated from P&L']:
            analysis['root_cause_type'] = 'P&L Multiplier Design Flaw'
            analysis['confidence_level'] = 'Very High'
            analysis['explanation'] = (
                "Balance sheet totals are incorrectly calculated by multiplying P&L values "
                "with ratio drivers, rather than summing actual balance sheet components. "
                "This fundamental design flaw causes imbalances when ratios become frozen "
                "or when P&L growth doesn't match balance sheet composition changes."
            )
            
            analysis['specific_issues'] = [
                "Balance sheet totals use P&L multipliers instead of component sums",
                "Historical ratios are frozen using AVERAGE() functions",
                "P&L values continue growing while ratios remain static",
                "Accounting equation (Assets = Liabilities + Equity) is violated"
            ]
            
            analysis['actionable_fixes'] = [
                {
                    'priority': 'CRITICAL',
                    'action': 'Replace P&L multiplier formulas with SUM() functions',
                    'description': 'Change balance sheet total formulas to sum actual balance sheet line items',
                    'example': 'Replace =G37*P&L!G9 with =SUM(G3:G10) for component accounts',
                    'expected_result': 'Balance sheet will balance by accounting identity'
                },
                {
                    'priority': 'HIGH', 
                    'action': 'Remove frozen ratio calculations',
                    'description': 'Eliminate AVERAGE() formulas that freeze historical ratios',
                    'example': 'Remove =AVERAGE(D37:F37) and use dynamic calculations',
                    'expected_result': 'Ratios will adjust to current business conditions'
                },
                {
                    'priority': 'MEDIUM',
                    'action': 'Implement proper balance sheet modeling',
                    'description': 'Build balance sheet from individual account projections',
                    'example': 'Project Cash, A/R, Inventory, etc. separately, then sum to totals',
                    'expected_result': 'Balance sheet will be internally consistent and balanced'
                }
            ]
        
        # Check for frozen ratios
        elif formula_analysis['frozen_ratios']:
            analysis['root_cause_type'] = 'Frozen Historical Ratios'
            analysis['confidence_level'] = 'High'
            analysis['explanation'] = (
                "Balance sheet calculations use frozen historical ratios that don't adjust "
                "to changing business conditions, causing imbalances as the business grows."
            )
            
            analysis['actionable_fixes'] = [
                {
                    'priority': 'HIGH',
                    'action': 'Replace frozen ratios with dynamic calculations',
                    'description': 'Remove AVERAGE() formulas and implement proper projections',
                    'example': 'Replace =AVERAGE(D37:F37) with =Revenue*Working_Capital_Ratio',
                    'expected_result': 'Balance sheet will adjust to business changes'
                }
            ]
        
        else:
            analysis['root_cause_type'] = 'Formula or Calculation Error'
            analysis['confidence_level'] = 'Medium'
            analysis['explanation'] = "Imbalance detected but specific root cause requires further investigation."
            
            analysis['actionable_fixes'] = [
                {
                    'priority': 'MEDIUM',
                    'action': 'Review balance sheet formulas for errors',
                    'description': 'Check all total formulas for calculation mistakes',
                    'example': 'Verify SUM ranges include all relevant accounts',
                    'expected_result': 'Identify and fix calculation errors'
                }
            ]
        
        return analysis
    
    def _extract_formula_refs(self, formula: str) -> List[str]:
        """Extract all cell and sheet references from a formula"""
        if not formula or not formula.startswith('='):
            return []
        
        refs = []
        # Pattern to match references like 'Sheet Name'!A1, Sheet!B2, A1:B2, etc.
        ref_pattern = r"(?:'[^']+'|[A-Za-z0-9 _().-]+)!\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?|[A-Z]{1,3}\d+(?::[A-Z]{1,3}\d+)?"
        
        matches = re.findall(ref_pattern, formula)
        for match in matches:
            refs.append(match)
        
        return refs
    
    def _diff_formulas_across_periods(self, sheet_name: str, row: int, 
                                    current_col: str, prev_col: str) -> Dict:
        """Compare formulas between periods to identify changes"""
        try:
            sheet = self.workbook_formulas[sheet_name]
            
            # Get formulas for current and previous period
            current_cell = sheet[f'{current_col}{row}']
            prev_cell = sheet[f'{prev_col}{row}']
            
            current_formula = current_cell.value if current_cell.value and str(current_cell.value).startswith('=') else None
            prev_formula = prev_cell.value if prev_cell.value and str(prev_cell.value).startswith('=') else None
            
            if current_formula == prev_formula:
                return {'changed': False}
            
            # Extract references from both formulas
            current_refs = self._extract_formula_refs(current_formula or '')
            prev_refs = self._extract_formula_refs(prev_formula or '')
            
            added_refs = [ref for ref in current_refs if ref not in prev_refs]
            removed_refs = [ref for ref in prev_refs if ref not in current_refs]
            
            # Check for new cross-sheet references
            new_cross_sheet = any('!' in ref for ref in added_refs)
            
            return {
                'changed': True,
                'old_formula': prev_formula,
                'new_formula': current_formula,
                'added_refs': added_refs,
                'removed_refs': removed_refs,
                'new_cross_sheet': new_cross_sheet,
                'cell_ref': f'{sheet_name}!{current_col}{row}'
            }
            
        except Exception as e:
            return {'changed': False, 'error': str(e)}
    
    def _identify_trigger_changes(self, period: str, bs_sheet_name: str) -> List[Dict]:
        """Identify formula changes that could trigger circular references"""
        changes = []
        
        try:
            # Find period columns
            period_cols = self._find_period_columns(bs_sheet_name)
            
            if period not in period_cols:
                return changes
            
            current_col = period_cols[period]
            # Find previous period column
            period_list = list(period_cols.keys())
            period_idx = period_list.index(period)
            if period_idx > 0:
                prev_period = period_list[period_idx - 1]
                prev_col = period_cols[prev_period]
            else:
                return changes  # No previous period to compare
            
            # Check key balance sheet rows for formula changes
            sheet = self.workbook_formulas[bs_sheet_name]
            
            # Look for "Cash" or similar rows that might reference cash flow
            for row in range(1, min(100, sheet.max_row + 1)):
                try:
                    # Check if this row contains "cash" or similar indicators
                    row_label_cell = sheet[f'A{row}']
                    if row_label_cell.value:
                        row_label = str(row_label_cell.value).lower()
                        if any(keyword in row_label for keyword in ['cash', 'total']):
                            diff = self._diff_formulas_across_periods(
                                bs_sheet_name, row, current_col, prev_col
                            )
                            if diff.get('changed') and diff.get('new_cross_sheet'):
                                # Check if it references cash flow sheet
                                added_refs = diff.get('added_refs', [])
                                cf_refs = [ref for ref in added_refs if any(
                                    cf_keyword in ref.lower() 
                                    for cf_keyword in ['cash flow', 'cashflow', 'cf', '4) cash flow']
                                )]
                                if cf_refs:
                                    changes.append({
                                        'period': period,
                                        'row_label': str(row_label_cell.value),
                                        'row': row,
                                        'col': current_col,
                                        'formula_change': diff,
                                        'cash_flow_refs': cf_refs,
                                        'severity': 'CRITICAL'
                                    })
                except:
                    continue
        except Exception as e:
            print(f"Error in _identify_trigger_changes: {e}")
        
        return changes
    
    def _find_period_columns(self, sheet_name: str) -> Dict[str, str]:
        """Find period columns in the sheet"""
        period_cols = {}
        
        try:
            sheet = self.workbook_formulas[sheet_name]
            
            # Look in first few rows for year patterns
            for row in range(1, min(10, sheet.max_row + 1)):
                for col in range(1, min(20, sheet.max_column + 1)):
                    cell = sheet.cell(row=row, column=col)
                    if cell.value:
                        cell_str = str(cell.value).strip()
                        # Check for year patterns like 2020, 2021P, 2023E, etc.
                        year_match = re.search(r'(20\d{2})[A-Z]*', cell_str)
                        if year_match:
                            from openpyxl.utils import get_column_letter
                            col_letter = get_column_letter(col)
                            # Store both the full period (2023P) and just year (2023)
                            period_cols[cell_str] = col_letter  # Full period like "2023P"
                            year_only = year_match.group(1)
                            period_cols[year_only] = col_letter  # Just year like "2023"
                    
        except Exception as e:
            print(f"Error finding period columns: {e}")
        return period_cols