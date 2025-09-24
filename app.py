import streamlit as st
import pandas as pd
import numpy as np
from modules.file_processor import FileProcessor
from modules.statement_detector import StatementDetector
from modules.balance_verifier import BalanceVerifier
from modules.assumption_detector import AssumptionDetector
from modules.error_analyzer import ErrorAnalyzer
from modules.visualizer import Visualizer
from modules.excel_model import ExcelModel
import plotly.express as px
import plotly.graph_objects as go

# Configure page
st.set_page_config(
    page_title="Financial Model Error Detection Tool",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
if 'uploaded_data' not in st.session_state:
    st.session_state.uploaded_data = None
if 'processed_data' not in st.session_state:
    st.session_state.processed_data = None
if 'analysis_results' not in st.session_state:
    st.session_state.analysis_results = None
if 'excel_model' not in st.session_state:
    st.session_state.excel_model = None
if 'uploaded_file_bytes' not in st.session_state:
    st.session_state.uploaded_file_bytes = None

def main():
    st.title("📊 Financial Model Error Detection Tool")
    st.markdown("Upload your 3-statement financial model to detect errors and analyze assumptions")
    
    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox("Select Page", [
        "📁 File Upload",
        "🔍 Statement Detection", 
        "⚖️ Balance Verification",
        "📈 Assumption Analysis",
        "🚨 Error Dashboard",
        "📊 Model Visualization"
    ])
    
    if page == "📁 File Upload":
        file_upload_page()
    elif page == "🔍 Statement Detection":
        statement_detection_page()
    elif page == "⚖️ Balance Verification":
        balance_verification_page()
    elif page == "📈 Assumption Analysis":
        assumption_analysis_page()
    elif page == "🚨 Error Dashboard":
        error_dashboard_page()
    elif page == "📊 Model Visualization":
        visualization_page()

def file_upload_page():
    st.header("📁 File Upload")
    st.markdown("Upload your Excel or CSV file containing the 3-statement financial model")
    
    # File uploader with drag and drop
    uploaded_file = st.file_uploader(
        "Choose a file",
        type=['xlsx', 'xls', 'csv'],
        help="Upload Excel (.xlsx, .xls) or CSV files containing your financial model"
    )
    
    if uploaded_file is not None:
        try:
            with st.spinner("Processing file..."):
                # Process the uploaded file
                processor = FileProcessor()
                data = processor.load_file(uploaded_file)
                st.session_state.uploaded_data = data
                
                # Store file bytes for Excel model analysis
                if uploaded_file.name.endswith(('.xlsx', '.xls')):
                    uploaded_file.seek(0)  # Reset file pointer
                    st.session_state.uploaded_file_bytes = uploaded_file.read()
                    uploaded_file.seek(0)  # Reset again for other processing
                
                # Display file info
                st.success(f"✅ File '{uploaded_file.name}' uploaded successfully!")
                
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("File Type", uploaded_file.type)
                    st.metric("File Size", f"{uploaded_file.size / 1024:.1f} KB")
                
                with col2:
                    if isinstance(data, dict):
                        st.metric("Number of Sheets", len(data))
                        sheet_names = list(data.keys())
                        st.write("**Sheets found:**", ", ".join(sheet_names))
                    else:
                        st.metric("Rows", len(data))
                        st.metric("Columns", len(data.columns))
                
                # Preview data
                st.subheader("📋 Data Preview")
                if isinstance(data, dict):
                    # Multiple sheets
                    selected_sheet = st.selectbox("Select sheet to preview", list(data.keys()))
                    st.dataframe(data[selected_sheet].head(10), width='stretch')
                else:
                    # Single sheet/CSV
                    st.dataframe(data.head(10), width='stretch')
                
                # Auto-analyze if data is uploaded
                if st.button("🔍 Start Analysis", type="primary"):
                    analyze_model()
                    
        except Exception as e:
            st.error(f"❌ Error processing file: {str(e)}")
    else:
        st.info("👆 Please upload a file to begin analysis")

def analyze_model():
    """Run the complete analysis pipeline"""
    if st.session_state.uploaded_data is None:
        st.error("No data uploaded")
        return
    
    with st.spinner("Analyzing financial model..."):
        try:
            data = st.session_state.uploaded_data
            
            # Step 0: Create Excel model for detailed analysis if available
            excel_model = None
            if st.session_state.uploaded_file_bytes:
                try:
                    excel_model = ExcelModel(excel_bytes=st.session_state.uploaded_file_bytes)
                    st.session_state.excel_model = excel_model
                except Exception as e:
                    st.warning(f"Could not create Excel model for detailed analysis: {str(e)}")
            
            # Step 1: Detect statements
            detector = StatementDetector()
            statements = detector.detect_statements(data)
            
            # Step 2: Verify balances with detailed analysis
            verifier = BalanceVerifier(excel_model)
            balance_results = verifier.verify_balances(statements)
            
            # Step 2b: Perform root cause analysis for imbalanced periods
            if balance_results.get('_needs_root_cause_analysis') and st.session_state.uploaded_file_bytes:
                try:
                    root_causes = verifier.perform_root_cause_analysis(
                        balance_results, excel_bytes=st.session_state.uploaded_file_bytes
                    )
                    if root_causes and not root_causes.get('error'):
                        balance_results['root_causes'] = root_causes
                except Exception as e:
                    st.warning(f"Root cause analysis failed: {str(e)}")
            
            # Step 3: Detect assumptions
            assumption_detector = AssumptionDetector()
            assumptions = assumption_detector.detect_assumptions(statements)
            
            # Step 4: Analyze errors
            error_analyzer = ErrorAnalyzer()
            errors = error_analyzer.analyze_errors(statements, balance_results, assumptions)
            
            # Store results
            st.session_state.processed_data = statements
            st.session_state.analysis_results = {
                'statements': statements,
                'balance_results': balance_results,
                'assumptions': assumptions,
                'errors': errors
            }
            
            st.success("✅ Analysis complete!")
            
            # Display summary of key findings
            st.subheader("📊 Summary of Key Findings")
            
            # Balance Sheet Analysis Summary
            if balance_results and 'balance_sheet' in balance_results:
                bs_results = balance_results['balance_sheet']
                if 'imbalances' in bs_results and bs_results['imbalances']:
                    st.error("🚨 **Balance Sheet Imbalance Detected**")
                    
                    total_imbalance = 0
                    for imbalance in bs_results['imbalances']:
                        total_imbalance += abs(imbalance.get('difference', 0))
                    
                    st.write(f"**Total Imbalance Amount:** ${total_imbalance:,.2f}")
                    st.write(f"**Number of Imbalanced Periods:** {len(bs_results['imbalances'])}")
                    
                    # Show where to find detailed analysis
                    st.info("📍 **Where to find details:**")
                    st.write("• Go to **Balance Verification** page for detailed balance sheet analysis")
                    st.write("• Check **Root Cause Analysis** page for specific errors and formulas")
                    st.write("• Review **Visualizations** page for charts and data flow diagrams")
                    
                    # Show root cause summary if available
                    if 'root_causes' in bs_results and bs_results['root_causes']:
                        root_causes = bs_results['root_causes']
                        
                        # Prioritize circular reference findings
                        if root_causes.get('root_cause_type') == 'Circular Reference Chain':
                            st.error("🚨 **ROOT CAUSE IDENTIFIED: Circular Reference Chain**")
                            st.write(f"**Confidence Level:** {root_causes.get('confidence_level', 'Unknown')}")
                            st.write(f"**Explanation:** {root_causes.get('explanation', 'No explanation available')}")
                            
                            if 'actionable_fixes' in root_causes and root_causes['actionable_fixes']:
                                st.write("**Critical Fixes Required:**")
                                for fix in root_causes['actionable_fixes'][:3]:  # Show top 3 fixes
                                    st.write(f"• {fix.get('action', 'Unknown action')}: {fix.get('description', 'No description')}")
                            
                            if 'specific_issues' in root_causes and root_causes['specific_issues']:
                                st.write("**Specific Issues:**")
                                for issue in root_causes['specific_issues'][:3]:  # Show top 3 issues
                                    st.write(f"• {issue}")
                        else:
                            if 'total_cells' in root_causes:
                                st.write(f"• **{len(root_causes['total_cells'])} calculation cells** identified for review")
                            if 'circular_references' in root_causes and root_causes['circular_references']:
                                st.warning(f"⚠️ **{len(root_causes['circular_references'])} circular references** detected")
                else:
                    st.success("✅ **Balance Sheet is Balanced**")
                    st.write("All Assets = Liabilities + Equity equations are satisfied")
            
            # Detailed Error Analysis Summary
            if errors:
                if isinstance(errors, dict):
                    all_errors = []
                    for error_list in errors.values():
                        if error_list:
                            all_errors.extend(error_list)
                    errors = all_errors
                
                if errors and len(errors) > 0:
                    st.warning(f"⚠️ **{len(errors)} potential errors** detected")
                    
                    # Group errors by severity
                    critical_errors = [e for e in errors if e.get('severity') == 'Critical']
                    high_errors = [e for e in errors if e.get('severity') == 'High']
                    other_errors = [e for e in errors if e.get('severity') not in ['Critical', 'High']]
                    
                    # Display Critical Errors
                    if critical_errors:
                        st.error("🚨 **Critical Errors:**")
                        for i, error in enumerate(critical_errors[:3]):  # Show top 3 critical
                            with st.expander(f"❌ {error.get('title', 'Critical Error')}"):
                                st.write(f"**Location:** {error.get('location', 'Unknown')}")
                                st.write(f"**Description:** {error.get('description', 'No description')}")
                                if error.get('suggested_fix'):
                                    st.write(f"**How to Fix:** {error.get('suggested_fix')}")
                                if error.get('affected_cells'):
                                    st.write(f"**Affected Cells:** {', '.join(error.get('affected_cells', []))}")
                    
                    # Display High Priority Errors
                    if high_errors:
                        st.warning("⚠️ **High Priority Errors:**")
                        for i, error in enumerate(high_errors[:2]):  # Show top 2 high priority
                            with st.expander(f"⚠️ {error.get('title', 'High Priority Error')}"):
                                st.write(f"**Location:** {error.get('location', 'Unknown')}")
                                st.write(f"**Description:** {error.get('description', 'No description')}")
                                if error.get('suggested_fix'):
                                    st.write(f"**How to Fix:** {error.get('suggested_fix')}")
                                if error.get('affected_cells'):
                                    st.write(f"**Affected Cells:** {', '.join(error.get('affected_cells', []))}")
                    
                    # Show summary for remaining errors
                    remaining_count = len(other_errors)
                    if remaining_count > 0:
                        st.info(f"💡 **{remaining_count} additional lower-priority errors** found - check the Error Analysis page for complete details")
                else:
                    st.success("✅ No errors detected in the financial model")
            
            # Assumptions Summary
            if assumptions:
                st.write("**Key Assumptions Detected:**")
                for stmt_type, stmt_assumptions in assumptions.items():
                    if stmt_assumptions:
                        st.write(f"• {stmt_type.replace('_', ' ').title()}: {len(stmt_assumptions)} assumptions found")
            
            st.info("👆 Navigate to the other pages above to view detailed analysis and visualizations.")
            
        except Exception as e:
            import traceback
            full_traceback = traceback.format_exc()
            st.error(f"❌ Analysis failed: {str(e)}")
            st.text("Full error details:")
            st.code(full_traceback)

def statement_detection_page():
    st.header("🔍 Statement Detection")
    
    if st.session_state.analysis_results is None:
        st.warning("⚠️ Please upload and analyze a file first")
        return
    
    statements = st.session_state.analysis_results['statements']
    
    st.subheader("Detected Financial Statements")
    
    # Display detected statements
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("Income Statement", "✅ Detected" if statements.get('income_statement') is not None else "❌ Not Found")
        if statements.get('income_statement') is not None:
            st.write(f"**Rows:** {len(statements['income_statement'])}")
    
    with col2:
        st.metric("Balance Sheet", "✅ Detected" if statements.get('balance_sheet') is not None else "❌ Not Found")
        if statements.get('balance_sheet') is not None:
            st.write(f"**Rows:** {len(statements['balance_sheet'])}")
    
    with col3:
        st.metric("Cash Flow Statement", "✅ Detected" if statements.get('cash_flow') is not None else "❌ Not Found")
        if statements.get('cash_flow') is not None:
            st.write(f"**Rows:** {len(statements['cash_flow'])}")
    
    # Show detailed view of each statement
    for statement_name, statement_data in statements.items():
        if statement_data is not None:
            st.subheader(f"📊 {statement_name.replace('_', ' ').title()}")
            st.dataframe(statement_data, width='stretch')

def balance_verification_page():
    st.header("⚖️ Balance Verification")
    
    if st.session_state.analysis_results is None:
        st.warning("⚠️ Please upload and analyze a file first")
        return
    
    balance_results = st.session_state.analysis_results['balance_results']
    
    st.subheader("Accounting Equation Verification")
    st.markdown("**Assets = Liabilities + Equity**")
    
    # Display balance check results
    if balance_results:
        for period, result in balance_results.items():
            # Skip internal keys that start with underscore
            if period.startswith('_'):
                continue
                
            with st.expander(f"📅 {period}", expanded=True):
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("Total Assets", f"${result.get('total_assets', 0):,.0f}")
                
                with col2:
                    st.metric("Total Liabilities", f"${result.get('total_liabilities', 0):,.0f}")
                
                with col3:
                    st.metric("Total Equity", f"${result.get('total_equity', 0):,.0f}")
                
                with col4:
                    imbalance = result.get('imbalance', 0)
                    st.metric("Imbalance", f"${imbalance:,.0f}", 
                             delta=None if imbalance == 0 else f"Error: ${abs(imbalance):,.0f}")
                
                # Show balance status
                if imbalance == 0:
                    st.success("✅ Balance Sheet is balanced")
                else:
                    st.error(f"❌ Balance Sheet is unbalanced by ${abs(imbalance):,.0f}")
                    
                    # Show detailed root cause analysis if available
                    if 'detailed_analysis' in result:
                        show_detailed_imbalance_analysis(result['detailed_analysis'], period)
                    
                    # Show potential causes
                    st.subheader("Potential Causes:")
                    causes = result.get('potential_causes', [])
                    for cause in causes:
                        st.write(f"• {cause}")
                        
                    # Show actionable fixes if available
                    if 'actionable_fixes' in result:
                        show_actionable_fixes(result['actionable_fixes'], period)
        
        # Show root cause analysis if available
        if 'root_causes' in balance_results:
            st.subheader("🔍 Forensic Root Cause Analysis")
            st.markdown("Deep analysis to identify the original source of calculation errors")
            
            for period, root_cause_data in balance_results['root_causes'].items():
                if period.startswith('_'):  # Skip metadata keys
                    continue
                show_root_cause_analysis(root_cause_data, period)
    else:
        st.warning("No balance verification results available")

def assumption_analysis_page():
    st.header("📈 Assumption Analysis")
    
    if st.session_state.analysis_results is None:
        st.warning("⚠️ Please upload and analyze a file first")
        return
    
    assumptions = st.session_state.analysis_results['assumptions']
    
    st.subheader("Detected Projection Assumptions")
    
    if assumptions:
        # Growth rates
        if 'growth_rates' in assumptions:
            st.subheader("📊 Growth Rates")
            growth_df = pd.DataFrame(assumptions['growth_rates'])
            if not growth_df.empty:
                st.dataframe(growth_df, width='stretch')
                
                # Visualize growth rates
                fig = px.line(growth_df, x='Period', y='Rate', color='Item',
                             title="Growth Rate Assumptions Over Time")
                st.plotly_chart(fig, use_container_width=True)
        
        # Margin assumptions
        if 'margins' in assumptions:
            st.subheader("💰 Margin Assumptions")
            margin_df = pd.DataFrame(assumptions['margins'])
            if not margin_df.empty:
                st.dataframe(margin_df, width='stretch')
        
        # Ratio assumptions
        if 'ratios' in assumptions:
            st.subheader("📏 Financial Ratios")
            ratio_df = pd.DataFrame(assumptions['ratios'])
            if not ratio_df.empty:
                st.dataframe(ratio_df, width='stretch')
        
        # Key drivers impact analysis
        st.subheader("🎯 Key Driver Impact Analysis")
        if 'key_drivers' in assumptions:
            drivers = assumptions['key_drivers']
            for driver in drivers:
                with st.expander(f"📍 {driver['name']}", expanded=False):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.write(f"**Current Value:** {driver.get('current_value', 'N/A')}")
                        st.write(f"**Impact:** {driver.get('impact_description', 'N/A')}")
                    with col2:
                        st.write(f"**Formula:** `{driver.get('formula', 'N/A')}`")
                        st.write(f"**Dependencies:** {', '.join(driver.get('dependencies', []))}")
    else:
        st.warning("No assumptions detected in the model")

def error_dashboard_page():
    st.header("🚨 Error Dashboard")
    
    if st.session_state.analysis_results is None:
        st.warning("⚠️ Please upload and analyze a file first")
        return
    
    errors = st.session_state.analysis_results['errors']
    
    # Error summary
    st.subheader("📋 Error Summary")
    
    if errors:
        total_errors = len(errors)
        critical_errors = len([e for e in errors if e.get('severity') == 'Critical'])
        warning_errors = len([e for e in errors if e.get('severity') == 'Warning'])
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Errors", total_errors)
        with col2:
            st.metric("Critical", critical_errors, delta=f"{critical_errors}/{total_errors}")
        with col3:
            st.metric("Warnings", warning_errors, delta=f"{warning_errors}/{total_errors}")
        
        # Error details
        st.subheader("🔍 Error Details")
        
        # Filter by severity
        severity_filter = st.selectbox("Filter by Severity", ["All", "Critical", "Warning", "Info"])
        
        filtered_errors = errors
        if severity_filter != "All":
            filtered_errors = [e for e in errors if e.get('severity') == severity_filter]
        
        for i, error in enumerate(filtered_errors):
            severity = error.get('severity', 'Unknown')
            
            # Color code by severity
            if severity == 'Critical':
                color = "🔴"
            elif severity == 'Warning':
                color = "🟡"
            else:
                color = "🔵"
            
            with st.expander(f"{color} {error.get('title', f'Error {i+1}')}", expanded=False):
                st.write(f"**Severity:** {severity}")
                st.write(f"**Location:** {error.get('location', 'Unknown')}")
                st.write(f"**Description:** {error.get('description', 'No description available')}")
                
                if 'suggested_fix' in error:
                    st.write(f"**Suggested Fix:** {error['suggested_fix']}")
                
                if 'affected_cells' in error:
                    st.write(f"**Affected Cells:** {', '.join(error['affected_cells'])}")
    else:
        st.success("🎉 No errors detected in the financial model!")

def visualization_page():
    st.header("📊 Model Visualization")
    
    if st.session_state.analysis_results is None:
        st.warning("⚠️ Please upload and analyze a file first")
        return
    
    statements = st.session_state.analysis_results['statements']
    visualizer = Visualizer()
    
    # Data flow visualization
    st.subheader("🔄 Model Data Flow")
    
    if statements:
        # Create network diagram of statement relationships
        fig = visualizer.create_data_flow_diagram(statements)
        if fig:
            st.plotly_chart(fig, use_container_width=True)
        
        # Financial statement trends
        st.subheader("📈 Financial Trends")
        
        # Revenue and profit trends
        if statements.get('income_statement') is not None:
            income_fig = visualizer.create_income_trends(statements['income_statement'])
            if income_fig:
                st.plotly_chart(income_fig, use_container_width=True)
        
        # Balance sheet composition
        if statements.get('balance_sheet') is not None:
            balance_fig = visualizer.create_balance_composition(statements['balance_sheet'])
            if balance_fig:
                st.plotly_chart(balance_fig, use_container_width=True)
        
        # Cash flow analysis
        if statements.get('cash_flow') is not None:
            cashflow_fig = visualizer.create_cashflow_waterfall(statements['cash_flow'])
            if cashflow_fig:
                st.plotly_chart(cashflow_fig, use_container_width=True)
        
        # Model structure overview
        st.subheader("🏗️ Model Structure")
        structure_data = visualizer.analyze_model_structure(statements)
        if structure_data:
            st.json(structure_data)
    else:
        st.warning("No financial statements available for visualization")

def show_detailed_imbalance_analysis(detailed_analysis, period):
    """Display detailed root cause analysis for imbalances"""
    st.subheader(f"🔍 Root Cause Analysis - {period}")
    
    # Show summary
    total_imbalance = detailed_analysis.get('total_imbalance', 0)
    reconciliation = detailed_analysis.get('reconciliation', {})
    
    col1, col2, col3 = st.columns(3)
    with col1:
        identified_amount = reconciliation.get('identified_net_impact', 0)
        st.metric("Identified Impact", f"${identified_amount:,.0f}")
    with col2:
        explanation_pct = reconciliation.get('explanation_percentage', 0)
        st.metric("Explained", f"{explanation_pct:.1f}%")
    with col3:
        unexplained = reconciliation.get('unexplained_amount', 0)
        st.metric("Unexplained", f"${unexplained:,.0f}")
    
    # Show total cells with formulas
    if detailed_analysis.get('total_cells'):
        st.subheader("📋 Total Cells Analysis")
        for total_type, cell_info in detailed_analysis['total_cells'].items():
            if cell_info:
                with st.expander(f"{total_type.replace('_', ' ').title()}: {cell_info['cell_ref']}", expanded=False):
                    st.write(f"**Value:** ${cell_info['value']:,.0f}")
                    if cell_info['formula']:
                        st.write(f"**Formula:** `{cell_info['formula']}`")
                    else:
                        st.warning("⚠️ Hard-coded value (no formula)")
    
    # Show missing components
    if detailed_analysis.get('missing_components'):
        st.subheader("❌ Missing Components")
        missing_df = pd.DataFrame(detailed_analysis['missing_components'])
        st.dataframe(missing_df, width='stretch')
        
        total_missing = sum(item['value'] for item in detailed_analysis['missing_components'])
        st.info(f"Total missing amount: ${total_missing:,.0f}")
    
    # Show extra components
    if detailed_analysis.get('extra_components'):
        st.subheader("➕ Extra Components")
        extra_df = pd.DataFrame(detailed_analysis['extra_components'])
        st.dataframe(extra_df, width='stretch')
        
        total_extra = sum(item['value'] for item in detailed_analysis['extra_components'])
        st.info(f"Total extra amount: ${total_extra:,.0f}")
    
    # Show broken links
    if detailed_analysis.get('broken_links'):
        st.subheader("🔗 Broken Cell References")
        for broken in detailed_analysis['broken_links']:
            st.error(f"**{broken['broken_reference']}** - {broken['description']}")
            st.write(f"Suggested fix: {broken['suggested_fix']}")

def show_actionable_fixes(actionable_fixes, period):
    """Display specific actionable fixes for the imbalance"""
    if not actionable_fixes:
        return
    
    st.subheader(f"🔧 Actionable Fixes - {period}")
    
    # Group by priority
    critical_fixes = [fix for fix in actionable_fixes if fix['priority'] == 'Critical']
    high_fixes = [fix for fix in actionable_fixes if fix['priority'] == 'High']
    
    if critical_fixes:
        st.write("**🚨 Critical Priority:**")
        for i, fix in enumerate(critical_fixes):
            with st.expander(f"Fix {i+1}: {fix['description']}", expanded=True):
                st.write(f"**Cell to fix:** `{fix['cell_to_fix']}`")
                st.write(f"**Action:** {fix['specific_action']}")
                st.write(f"**Expected impact:** {fix['expected_impact']}")
    
    if high_fixes:
        st.write("**⚡ High Priority:**")
        for i, fix in enumerate(high_fixes):
            with st.expander(f"Fix {i+1}: {fix['description']}", expanded=False):
                st.write(f"**Cell to fix:** `{fix['cell_to_fix']}`")
                st.write(f"**Action:** {fix['specific_action']}")
                st.write(f"**Expected impact:** {fix['expected_impact']}")

def show_root_cause_analysis(root_cause_data, period):
    """Display forensic root cause analysis results"""
    if not root_cause_data:
        return
    
    with st.expander(f"🔍 {period} - Root Cause Analysis", expanded=True):
        # Show main findings
        st.subheader("🎯 Root Cause Classification")
        
        root_cause_type = root_cause_data.get('root_cause_type', 'Unknown')
        confidence = root_cause_data.get('confidence_level', 'Low')
        imbalance = root_cause_data.get('imbalance_amount', 0)
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Root Cause Type", root_cause_type)
        with col2:
            st.metric("Confidence Level", confidence)
        with col3:
            st.metric("Imbalance Amount", f"${imbalance:,.0f}")
        
        # Show explanation
        explanation = root_cause_data.get('explanation', '')
        if explanation:
            st.info(f"**Explanation:** {explanation}")
        
        # Show specific issues
        specific_issues = root_cause_data.get('specific_issues', [])
        if specific_issues:
            st.subheader("🚨 Specific Issues Identified:")
            for issue in specific_issues:
                st.write(f"• {issue}")
        
        # Show formula problems
        formula_problems = root_cause_data.get('formula_problems', [])
        if formula_problems:
            st.subheader("📝 Formula Problems:")
            for problem in formula_problems:
                severity = problem.get('severity', 'Unknown')
                if severity == 'CRITICAL':
                    st.error(f"**{problem.get('type', 'Issue')}:** {problem.get('description', 'N/A')}")
                    st.write(f"   Cell: `{problem.get('cell', 'Unknown')}`")
                    st.write(f"   Formula: `{problem.get('formula', 'N/A')}`")
                    st.write(f"   Issue: {problem.get('issue', 'N/A')}")
                else:
                    st.warning(f"**{problem.get('type', 'Issue')}:** {problem.get('description', 'N/A')}")
        
        # Show actionable fixes
        actionable_fixes = root_cause_data.get('actionable_fixes', [])
        if actionable_fixes:
            st.subheader("🔧 Recommended Fixes:")
            for fix in actionable_fixes:
                priority = fix.get('priority', 'Medium')
                if priority == 'CRITICAL':
                    st.error(f"**{priority}:** {fix.get('action', 'N/A')}")
                elif priority == 'HIGH':
                    st.warning(f"**{priority}:** {fix.get('action', 'N/A')}")
                else:
                    st.info(f"**{priority}:** {fix.get('action', 'N/A')}")
                
                st.write(f"   Description: {fix.get('description', 'N/A')}")
                st.write(f"   Expected Result: {fix.get('expected_result', 'N/A')}")
                
                if fix.get('example'):
                    st.code(fix['example'], language='excel')

if __name__ == "__main__":
    main()
