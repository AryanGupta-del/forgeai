# How the demo documents were produced

The demo documents are LLM-synthesised (permitted by the assignment). They were drafted with these prompts, then lightly edited
so that facts are concrete, numeric and internally consistent (which makes grounding checkable).

**HR demo (3 documents)**
> Write a realistic 300-word "Leave Policy" for shore staff of a shipping company as numbered clauses. Every clause must contain
> at least one concrete number (days, hours, USD, deadlines). Repeat for "Code of Conduct and Grievance Procedure" and "Travel and
> Expense Policy". Do NOT include anything about payroll, salary, tax or pensions.

The brief deliberately asks for payroll and pension answers, which no document supports. This tests the groundability guard.

**Ship-spares demo (CSV + 2 text documents)**
> Create a CSV catalogue of 12 marine engine/deck/boiler spare parts with columns part_no, description, equipment, supplier,
> unit_price_usd, lead_time_days, stock_qty, min_order_qty. Then write "Supplier Terms and Conditions" and "Procurement Procedure
> for Vessel Spares" with numeric clauses (payment days, discount tiers, approval limits in USD).

The brief needs csv_lookup, calculator and current_date, and must NOT get the weather tool: this tests tool selection.
You can swap any .txt for a PDF (the loader reads PDFs with pypdf).
