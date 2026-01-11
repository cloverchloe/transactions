import streamlit as st
import pandas as pd
import numpy as np
import json
import os
import plotly.express as px

st.set_page_config(page_title = 'Financial Transactions', page_icon='💰', layout='wide')

base_dir = os.path.dirname(os.path.abspath(__file__))
category_file = os.path.join(base_dir, "categories.json")

if 'categories' not in st.session_state:
    if os.path.exists(category_file):
        with open(category_file, 'r') as f:
            st.session_state['categories'] = json.load(f)
    else:
        st.session_state.categories = {'Uncategorized': []}

def save_categories():
    with open(category_file, 'w' ) as f:
        json.dump(st.session_state.categories, f)

def categorize_transactions(df):
    df['Category'] = 'Uncategorized'

    for category, keywords in st.session_state.categories.items():
        if category == 'Uncategorized' or not keywords:
            continue

        lowered_keywords = [keyword.lower().strip() for keyword in keywords]

        for idx, row in df.iterrows():
            if df.at[idx, 'Category'] != 'Uncategorized':
                continue

            details = row['Details'].lower().strip()

            if details in lowered_keywords:
                df.at[idx, 'Category'] = category
                continue

            if any(keyword in details for keyword in lowered_keywords):
                df.at[idx, 'Category'] = category

    with st.expander('Show Full Transaction Table'):
        st.dataframe(df, use_container_width=True)

    return df

account_type = st.selectbox('Select statement type:', ['Credit Card', 'Debit Card'], key='account_type')
if 'last_account_type' not in st.session_state:
    st.session_state.last_account_type = account_type

if st.session_state.last_account_type != account_type:
    st.session_state.pop('credit_df', None)
    st.session_state.pop('debit_df', None)

    st.session_state.uploader_key = st.session_state.get('uploader_key', 0) + 1
    st.session_state.last_account_type = account_type

def load_transactions(file, account_type):
    try:
        df = pd.read_csv(file)
        df.columns = [col.strip() for col in df.columns]

        if 'Date' in df.columns:
            df['Date'] = pd.to_datetime(df['Date'], errors='coerce')

        if account_type == 'Credit Card':
            df['Debit'] = pd.to_numeric(df['Debit'].astype(str).str.replace(',', ''), errors='coerce').fillna(0)
            df['Credit'] = pd.to_numeric(df['Credit'].astype(str).str.replace(',', ''), errors='coerce').fillna(0)

            if {'Debit', 'Credit'}.issubset(df.columns):
                df['Debit'] = pd.to_numeric(df['Debit'], errors='coerce').fillna(0)
                df['Credit'] = pd.to_numeric(df['Credit'], errors='coerce').fillna(0)
                df['Amount'] = df['Credit'] - df['Debit']
                df = df.drop(columns=['Debit', 'Credit'])

            if 'Card Number' in df.columns:
                df = df.drop(columns=['Card Number'])
            df['Type (Credit/Debit)'] = np.where(df['Amount'] < 0, 'Debit', np.where(df['Amount'] > 0, 'Credit', 'Neutral'))

        elif account_type == 'Debit Card':
            df['Amount'] = df['Amount Received'].fillna(0) - df['Amount Spent'].fillna(0)
            df['Type (Received/Spent)'] = df['Amount'].apply(lambda x: 'Received' if x > 0 else 'Spent')
            df = df.drop(columns=['Amount Spent', 'Amount Received'])

        return categorize_transactions(df)

    except Exception as e:
        st.error(f'Error processing file:{str(e)}')
        return None

def add_keyword_to_category(category, keyword):
    keyword = keyword.strip()
    if keyword and keyword not in st.session_state.categories[category]:
        st.session_state.categories[category].append(keyword)
        save_categories()
        return True
    return False

def main():
    st.title('Transaction Statement Breakdown')

    uploaded_file = st.file_uploader('Upload your transactions statement here:', type=['csv'], key=f"uploader_{st.session_state.get('uploader_key', 0)}")

    if uploaded_file is not None:
        df = load_transactions(uploaded_file, account_type)

        if account_type == "Credit Card":
            credit_df = df[df['Type (Credit/Debit)'] == 'Credit'].copy()
            debit_df = df[df['Type (Credit/Debit)'] == 'Debit'].copy()

            st.session_state.credit_df = credit_df.copy()
            st.session_state.debit_df = debit_df.copy()

            credit_df["Amount"] = credit_df["Amount"].abs()
            debit_df["Amount"] = debit_df["Amount"].abs()

            tab1, tab2 = st.tabs(['Expenses', 'Payments to Card'])
            with tab1:
                new_category = st.text_input('New Category Name', key='new_category_credit_text')
                add_button = st.button('Add Category', key='new_category_credit_button')

                if add_button and new_category:
                    if new_category not in st.session_state.categories:
                        st.session_state.categories[new_category] = []
                        save_categories()
                        st.rerun()

                st.subheader('Transaction History')

                edited_df = st.data_editor(
                    st.session_state.credit_df[['Date', 'Details', 'Amount', 'Category']],
                    column_config={
                        'Date': st.column_config.DateColumn('Date', format='MM/DD/YYYY'),
                        'Amount': st.column_config.NumberColumn('Amount', format='%.2f CAD'),
                        'Category': st.column_config.SelectboxColumn('Category', options=sorted(
                            list(st.session_state.categories.keys()), key=str.lower)),
                    },
                    hide_index=True,
                    use_container_width=True,
                    key='credit_category_editor'
                )

                save_button = st.button('Apply Changes', type='primary', key='apply_changes_credit_button')
                if save_button:
                    for idx, row in edited_df.iterrows():
                        new_category = row['Category']
                        if row['Category'] == st.session_state.credit_df.at[idx, 'Category']:
                            continue

                        details = row['Details']
                        st.session_state.credit_df.at[idx, 'Category'] = new_category
                        add_keyword_to_category(new_category, details)

                st.subheader('Expenses Summary')
                total_payments = credit_df['Amount'].sum()
                st.metric('Total Expenses', f'{total_payments:,.2f} CAD')
                category_totals = st.session_state.credit_df.groupby('Category')['Amount'].sum().reset_index()
                category_totals = category_totals.sort_values('Amount', ascending=False)

                st.dataframe(category_totals, column_config={'Amount': st.column_config.NumberColumn('Amount', format='%.2f CAD')}, use_container_width=True, hide_index=True)

                fig = px.pie(category_totals, values='Amount', names='Category', title='Expenses by Category')
                st.plotly_chart(fig, use_container_width=True)

            with tab2:
                new_category = st.text_input('New Category Name', key='new_category_debit_text')
                add_button = st.button('Add Category', key='new_category_debit_button')

                if add_button and new_category:
                    if new_category not in st.session_state.categories:
                        st.session_state.categories[new_category] = []
                        save_categories()
                        st.rerun()

                st.subheader('Payments Summary')
                total_payments = debit_df['Amount'].sum()
                st.metric('Total Payments', f'{total_payments:,.2f} CAD')

                edited_df = st.data_editor(
                    st.session_state.debit_df[['Date', 'Details', 'Amount', 'Category']],
                    column_config={
                        'Date': st.column_config.DateColumn('Date', format='MM/DD/YYYY'),
                        'Amount': st.column_config.NumberColumn('Amount', format='%.2f CAD'),
                        'Category': st.column_config.SelectboxColumn('Category', options=sorted(
                            list(st.session_state.categories.keys()), key=str.lower)),
                    },
                    hide_index=True,
                    use_container_width=True,
                    key='debit_category_editor'
                )

                save_button = st.button('Apply Changes', type='primary', key='apply_changes_debit_button')
                if save_button:
                    for idx, row in edited_df.iterrows():
                        new_category = row['Category']
                        if row['Category'] == st.session_state.debit_df.at[idx, 'Category']:
                            continue

                        details = row['Details']
                        st.session_state.debit_df.at[idx, 'Category'] = new_category
                        add_keyword_to_category(new_category, details)

        if account_type == 'Debit Card':
            spent_df = df[df['Type (Received/Spent)'] == 'Spent'].copy()
            received_df = df[df['Type (Received/Spent)'] == 'Received'].copy()

            spent_df['Amount'] = spent_df['Amount'].abs()

            st.session_state.spent_df = spent_df.copy()
            st.session_state.received_df = received_df.copy()

            tab1, tab2 = st.tabs(['Outgoing Spending', 'Incoming Payments'])
            with tab1:
                new_category = st.text_input('New Category Name', key='new_category_spent_text')
                add_button = st.button('Add Category', key='new_category_spent_button')

                if add_button and new_category:
                    if new_category not in st.session_state.categories:
                        st.session_state.categories[new_category] = []
                        save_categories()
                        st.rerun()

                st.subheader('Transaction History')

                edited_df = st.data_editor(
                    st.session_state.spent_df[['Date', 'Details', 'Amount', 'Category']],
                    column_config={
                        'Date': st.column_config.DateColumn('Date', format='MM/DD/YYYY'),
                        'Amount': st.column_config.NumberColumn('Amount', format='%.2f CAD'),
                        'Category': st.column_config.SelectboxColumn('Category', options=sorted(
                            list(st.session_state.categories.keys()), key=str.lower)),
                    },
                    hide_index=True,
                    use_container_width=True,
                    key='spent_category_editor'
                )

                save_button = st.button('Apply Changes', type='primary', key='apply_changes_spent_button')
                if save_button:
                    for idx, row in edited_df.iterrows():
                        new_category = row['Category']
                        if row['Category'] == st.session_state.spent_df.at[idx, 'Category']:
                            continue

                        details = row['Details']
                        st.session_state.spent_df.at[idx, 'Category'] = new_category
                        add_keyword_to_category(new_category, details)

                st.subheader('Spending Summary')
                total_payments = spent_df['Amount'].sum()
                st.metric('Total Spending', f'{total_payments:,.2f} CAD')
                category_totals = st.session_state.spent_df.groupby('Category')['Amount'].sum().reset_index()
                category_totals = category_totals.sort_values('Amount', ascending=False)

                st.dataframe(category_totals,
                             column_config={'Amount': st.column_config.NumberColumn('Amount', format='%.2f CAD')},
                             use_container_width=True, hide_index=True)

                fig = px.pie(category_totals, values='Amount', names='Category', title='Spending by Category')
                st.plotly_chart(fig, use_container_width=True)

            with tab2:
                new_category = st.text_input('New Category Name', key='new_category_received_text')
                add_button = st.button('Add Category', key='new_category_received_button')

                if add_button and new_category:
                    if new_category not in st.session_state.categories:
                        st.session_state.categories[new_category] = []
                        save_categories()
                        st.rerun()

                st.subheader('Payments Received Summary')
                total_payments = received_df['Amount'].sum()
                st.metric('Total Payments Received', f'{total_payments:,.2f} CAD')

                edited_df = st.data_editor(
                    st.session_state.received_df[['Date', 'Details', 'Amount', 'Category']],
                    column_config={
                        'Date': st.column_config.DateColumn('Date', format='MM/DD/YYYY'),
                        'Amount': st.column_config.NumberColumn('Amount', format='%.2f CAD'),
                        'Category': st.column_config.SelectboxColumn('Category', options=sorted(
                            list(st.session_state.categories.keys()), key=str.lower)),
                    },
                    hide_index=True,
                    use_container_width=True,
                    key='received_category_editor'
                )

                save_button = st.button('Apply Changes', type='primary', key='apply_changes_received_button')
                if save_button:
                    for idx, row in edited_df.iterrows():
                        new_category = row['Category']
                        if row['Category'] == st.session_state.received_df.at[idx, 'Category']:
                            continue

                        details = row['Details']
                        st.session_state.received_df.at[idx, 'Category'] = new_category
                        add_keyword_to_category(new_category, details)

main()

